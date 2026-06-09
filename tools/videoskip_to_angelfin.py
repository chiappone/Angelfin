#!/usr/bin/env python3
"""
VideoSkip → Angelfin filter converter.

Scrapes the VideoSkip Exchange (https://videoskip.herokuapp.com/exchange/)
for skip files matching movies in your Jellyfin library, downloads the .skp
files, and converts them to Angelfin filter JSON format.

Usage:
  # Single movie by title
  python3 videoskip_to_angelfin.py --search "The Matrix"

  # Single movie by VideoSkip video ID
  python3 videoskip_to_angelfin.py --video-id 536

  # Batch: scan Jellyfin library, find matches on VideoSkip
  python3 videoskip_to_angelfin.py --jellyfin-url http://192.168.69.210:8096 \\
      --jellyfin-key API_KEY --out ./angelfin-filters

  # From a local media directory (uses filenames for matching)
  python3 videoskip_to_angelfin.py --library /media/movies --out ./angelfin-filters

Output: one Angelfin filter JSON per movie, schema-valid per angelfin-filter.schema.json
"""

import argparse
import json
import os
import re
import sys
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from html.parser import HTMLParser

BASE = "https://videoskip.herokuapp.com"

# ---- VideoSkip category → Angelfin category mapping ----
CATEGORY_MAP = {
    # IMDB Parents Guide terms used by VideoSkip
    "nudity":     {"category": "sexNudity",   "subcategory": "nudity"},
    "sex":        {"category": "sexNudity",   "subcategory": "sexualContent"},
    "violence":   {"category": "violence",    "subcategory": "gore"},
    "gore":       {"category": "violence",    "subcategory": "gore"},
    "profanity":  {"category": "language",    "subcategory": "profanity"},
    "profane":    {"category": "language",    "subcategory": "profanity"},
    "alcohol":    {"category": "substances",  "subcategory": "alcohol"},
    "drugs":      {"category": "substances",  "subcategory": "drugUse"},
    "frightening":{"category": "violence",    "subcategory": "intense"},
    "intense":    {"category": "violence",    "subcategory": "intense"},
    "language":   {"category": "language",    "subcategory": "profanity"},
    "scary":      {"category": "violence",    "subcategory": "intense"},
}

# VideoSkip severity (1=mild, 2=medium, 3=severe) → Angelfin (1-5)
SEVERITY_MAP = {1: 2, 2: 3, 3: 5}

# Handling labels from VideoSkip that map to actions
MUTE_LABELS = {"audio", "sound", "mute"}
SKIP_LABELS = {"video", "image", "blank", "blur", "fast", "skip", "img"}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Angelfin-converter/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        print(f"  HTTP {e.code} for {url}", file=sys.stderr)
        return None


# ---- HTML Parsers ----

class LinkParser(HTMLParser):
    """Extract all href links matching a pattern."""
    def __init__(self, pattern=None):
        super().__init__()
        self.pattern = pattern
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href", "")
            if self.pattern is None or self.pattern in href:
                self.links.append(href)


class SkipFileParser(HTMLParser):
    """Parse a VideoSkip movie page to find the skip file ID(s) and metadata."""
    def __init__(self):
        super().__init__()
        self.skip_ids = []
        self.imdb_id = None
        self.tmdb_id = None
        self.year = None
        self.in_skip_link = False
        self.in_imdb_link = False
        self._href = None
        self.text_parts = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        href = d.get("href", "")
        if "/exchange/skip/" in href:
            self.skip_ids.append(href.strip("/").split("/")[-1])
            self._href = href
            self.in_skip_link = True
        elif "imdb.com/title/" in href:
            m = re.search(r"(tt\d+)", href)
            if m:
                self.imdb_id = m.group(1)
        self.text_parts.append("")

    def handle_endtag(self, tag):
        text = "".join(self.text_parts)
        if tag == "a" and self.in_skip_link:
            self.in_skip_link = False
        self.text_parts.pop()

    def handle_data(self, data):
        if self.text_parts:
            self.text_parts[-1] += data


class VideoListParser(HTMLParser):
    """Parse browse pages to extract video links."""
    def __init__(self):
        super().__init__()
        self.videos = []  # [(title, url), ...]
        self._in_a = False
        self._href = ""
        self._text = ""

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "a" and "/exchange/videos/" in d.get("href", ""):
            self._in_a = True
            self._href = d["href"]
            self._text = ""

    def handle_endtag(self, tag):
        if tag == "a" and self._in_a:
            self._in_a = False
            title = self._text.strip()
            if title and self._href:
                self.videos.append((title, self._href))

    def handle_data(self, data):
        if self._in_a:
            self._text += data


# ---- .skp parser ----

def parse_time(t):
    """Parse VideoSkip time format HH:MM:SS.ms or MM:SS.ms → milliseconds."""
    t = t.strip()
    m = re.match(r"(\d+):(\d+):(\d+)\.(\d+)", t)
    if m:
        h, mn, s, ms = (int(x) for x in m.groups())
        return ((h * 60 + mn) * 60 + s) * 1000 + ms
    m = re.match(r"(\d+):(\d+)\.(\d+)", t)
    if m:
        mn, s, ms = (int(x) for x in m.groups())
        return (mn * 60 + s) * 1000 + ms
    m = re.match(r"(\d+):(\d+):(\d+)", t)
    if m:
        h, mn, s = (int(x) for x in m.groups())
        return ((h * 60 + mn) * 60 + s) * 1000
    return None


def parse_skp(text):
    """Parse a VideoSkip .skp file into structured entries.
    Returns (sync_anchor_ms, entries[]).
    Each entry: {startMs, endMs, categories[], severity, handling, raw_label}
    """
    lines = text.strip().splitlines()
    entries = []
    sync_anchor = None
    i = 0

    while i < len(lines):
        line = lines[i].strip()

        # Skip empty lines
        if not line:
            i += 1
            continue

        # Check for base64 screenshot data — skip it
        if line.startswith("data:image"):
            # Skip all base64 lines until we hit a non-base64 line
            while i < len(lines) and lines[i].strip().startswith("data:image"):
                i += 1
            continue

        # Check for sync anchor (single timestamp, no arrow)
        if "-->" not in line and not line.startswith("data:"):
            t = parse_time(line)
            if t is not None:
                if sync_anchor is None:
                    sync_anchor = t
                i += 1
                continue

        # Check for time range: start --> end
        if "-->" in line:
            parts = line.split("-->")
            start = parse_time(parts[0])
            end = parse_time(parts[1])
            if start is None or end is None:
                i += 1
                continue

            # Next non-empty line has the category/label
            i += 1
            label_line = ""
            while i < len(lines) and not lines[i].strip():
                i += 1
            if i < len(lines):
                label_line = lines[i].strip()

            # Parse label line: "Category N [handling keywords]"
            entries.append({
                "startMs": start,
                "endMs": end,
                "label_line": label_line,
            })
            i += 1
            continue

        i += 1

    return sync_anchor, entries


def classify_label(label_line):
    """Parse VideoSkip label line into Angelfin category, severity, action."""
    parts = label_line.lower().split()
    if not parts:
        return "misc", 3, "skip"

    # Find severity (number 1-3)
    severity = 3
    category_word = parts[0]
    handling = parts[1:] if len(parts) > 1 else []

    # Extract severity from end
    if parts[-1].isdigit():
        severity = int(parts[-1])
        parts = parts[:-1]
        category_word = parts[0] if parts else "violence"
        handling = parts[1:] if len(parts) > 1 else []

    # Determine action from handling labels
    action = "skip"
    for h in handling:
        if h.lower() in MUTE_LABELS:
            action = "mute"
            break
        elif h.lower() in SKIP_LABELS:
            action = "skip"
            break

    # Map category
    best_match = None
    for key, val in CATEGORY_MAP.items():
        if key in category_word:
            best_match = val
            break
    # Also check full label line for category keywords
    if best_match is None:
        full_lower = label_line.lower()
        for key, val in CATEGORY_MAP.items():
            if key in full_lower:
                best_match = val
                break
    if best_match is None:
        best_match = {"category": "misc", "subcategory": ""}

    angelfin_sev = SEVERITY_MAP.get(severity, severity)

    return best_match["category"], angelfin_sev, action


def skp_to_angelfin(skp_text, title, year=None, imdb_id=None, tmdb_id=None):
    """Convert a raw .skp file to an Angelfin filter set dict."""
    sync_anchor, entries = parse_skp(skp_text)

    filters = []
    for i, entry in enumerate(entries):
        cat, sev, action = classify_label(entry["label_line"])
        filters.append({
            "id": f"vs-{i+1:04d}",
            "startMs": entry["startMs"],
            "endMs": entry["endMs"],
            "action": action,
            "category": cat,
            "subcategory": classify_label(entry["label_line"])[0],  # reuse cat for sub if needed
            "severity": sev,
            "label": entry["label_line"],
            "fadeMs": 40 if action == "mute" else 0,
        })

    result = {
        "schemaVersion": "1.0",
        "title": title,
        "mediaType": "movie",
        "release": {
            "label": f"VideoSkip community filter",
            "runtimeMs": max((f["endMs"] for f in filters), default=0),
        },
        "source": {
            "author": "videoskip-exchange",
            "notes": f"Converted from VideoSkip .skp format. Sync anchor at {sync_anchor}ms."
        },
        "filters": filters,
    }
    if year:
        result["year"] = year
    if imdb_id or tmdb_id:
        result["ids"] = {}
        if imdb_id:
            result["ids"]["imdb"] = imdb_id
        if tmdb_id:
            result["ids"]["tmdb"] = tmdb_id

    return result


# ---- VideoSkip Exchange scraping ----

def search_videoskip(query):
    """Search VideoSkip exchange for a movie title. Returns list of (title, video_url)."""
    encoded = urllib.parse.quote(query)
    url = f"{BASE}/exchange/search/?q={encoded}"
    html = fetch(url)
    if not html:
        return []
    parser = VideoListParser()
    parser.feed(html)
    return parser.videos


def get_video_page(video_path):
    """Fetch a VideoSkip video page and extract skip file IDs + metadata."""
    url = f"{BASE}{video_path}"
    html = fetch(url)
    if not html:
        return None, [], None, None, None
    parser = SkipFileParser()
    parser.feed(html)

    # Extract year from title patterns
    title = None
    m = re.search(r"<h1>(.*?)</h1>", html)
    if m:
        title = m.group(1).strip()

    year = None
    if title:
        ym = re.search(r"\((\d{4})\)", title)
        if ym:
            year = int(ym.group(1))

    return title, parser.skip_ids, parser.imdb_id, None, year


def download_skp(skip_id):
    """Download a .skp file from VideoSkip."""
    url = f"{BASE}/exchange/skip/{skip_id}/download/"
    text = fetch(url)
    return text


def convert_movie(title_query, out_dir, skip_id=None):
    """Full pipeline: search → find → download → convert → save."""
    print(f"Looking up: {title_query}")

    if skip_id:
        print(f"  Using skip file {skip_id}")
        title = title_query
        skp_text = download_skp(skip_id)
        if not skp_text:
            print("  Failed to download skip file")
            return None
        year = None
        imdb_id = None
        fset = skp_to_angelfin(skp_text, title, year=year, imdb_id=imdb_id)
    else:
        results = search_videoskip(title_query)
        if not results:
            print(f"  No results on VideoSkip for '{title_query}'")
            return None

        # Pick best match
        best_title, best_url = None, None
        for vt, vu in results:
            # Simple fuzzy: check if query words are in result
            query_lower = title_query.lower()
            if query_lower.replace(" ", "") in vt.lower().replace(" ", ""):
                best_title, best_url = vt, vu
                break
        if not best_title:
            best_title, best_url = results[0]

        print(f"  Found: {best_title} ({best_url})")
        title, skip_ids, imdb_id, _, year = get_video_page(best_url)
        if not skip_ids:
            print("  No skip files available")
            return None

        print(f"  Skip files: {skip_ids}")
        skp_text = download_skp(skip_ids[0])
        if not skp_text:
            print("  Failed to download skip file")
            return None

        fset = skp_to_angelfin(skp_text, title or title_query, year=year, imdb_id=imdb_id)

    os.makedirs(out_dir, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9]+", "_", fset["title"]).strip("_") or "title"
    year_suffix = f"_{fset['year']}" if fset.get("year") else ""
    outpath = Path(out_dir) / f"{safe}{year_suffix}.json"
    with open(outpath, "w") as f:
        json.dump(fset, f, indent=2)

    print(f"  ✅ {len(fset['filters'])} filters → {outpath.name}")
    return outpath


# ---- Jellyfin library scan ----

def scan_jellyfin_library(jellyfin_url, api_key, out_dir):
    """Scan Jellyfin library for movies and try to match each on VideoSkip."""
    # Get all movies
    url = f"{jellyfin_url}/Items?Recursive=true&IncludeItemTypes=Movie&Fields=ProviderIds,ProductionYear&api_key={api_key}"
    data = fetch(url)
    if not data:
        print("Failed to fetch Jellyfin library")
        return

    items = json.loads(data).get("Items", [])
    print(f"Found {len(items)} movies in Jellyfin library")

    found = 0
    for item in items[:20]:  # limit to avoid hammering
        name = item["Name"]
        year = item.get("ProductionYear")
        imdb = item.get("ProviderIds", {}).get("Imdb", "")
        tmdb = item.get("ProviderIds", {}).get("Tmdb", "")

        # Check if we already have a filter for this movie
        if imdb:
            safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")
            existing = Path(out_dir) / f"{safe}_{year}.json" if year else Path(out_dir) / f"{safe}.json"
            # Simple check - skip if file exists
            # Actually let's just try all

        print(f"\n[{found+1}] {name} ({year}) IMDB={imdb} TMDB={tmdb}")
        result = convert_movie(name, out_dir)
        if result:
            found += 1

    print(f"\nDone. Converted {found}/{len(items[:20])} movies.")


def scan_local_library(library_dir, out_dir):
    """Scan a local media directory for movies and try to match on VideoSkip."""
    path = Path(library_dir)
    files = sorted(p for p in path.rglob("*") if p.suffix.lower() in {".mkv", ".mp4", ".m4v", ".avi", ".webm"})
    print(f"Found {len(files)} video files")

    found = 0
    for f in files[:20]:
        title, year = parse_title_year(f)
        if not title:
            continue
        print(f"\n[{found+1}] {title} ({year})")
        result = convert_movie(title, out_dir)
        if result:
            found += 1

    print(f"\nDone. Converted {found}/{min(len(files), 20)} movies.")


def parse_title_year(path: Path):
    for candidate in (path.parent.name, path.stem):
        m = re.match(r"^(?P<title>.+?)\s*\((?P<year>(?:19|20)\d{2})\)", candidate)
        if m:
            return m.group("title").strip(), int(m.group("year"))
    title = re.split(r"\b(?:1080p|720p|2160p|WEBDL|WEBRip|BluRay|x264|x265)\b",
                     path.stem, 1, flags=re.I)[0]
    title = re.sub(r"[._]", " ", title).strip(" -")
    return title, None


# ---- Main ----

def main():
    ap = argparse.ArgumentParser(description="Convert VideoSkip filters to Angelfin format")
    ap.add_argument("--search", help="Search for a movie by title")
    ap.add_argument("--video-id", help="VideoSkip video ID (bypass search)")
    ap.add_argument("--skip-id", help="VideoSkip skip file ID (direct download)")
    ap.add_argument("--title", help="Override title for output file")
    ap.add_argument("--out", default="./angelfin-filters", help="Output directory")
    ap.add_argument("--jellyfin-url", help="Jellyfin server URL for batch scanning")
    ap.add_argument("--jellyfin-key", help="Jellyfin API key for batch scanning")
    ap.add_argument("--library", help="Local media library directory for batch scanning")
    args = ap.parse_args()

    if args.jellyfin_url and args.jellyfin_key:
        scan_jellyfin_library(args.jellyfin_url, args.jellyfin_key, args.out)
    elif args.library:
        scan_local_library(args.library, args.out)
    elif args.search:
        convert_movie(args.search, args.out, skip_id=args.skip_id)
    elif args.video_id:
        convert_movie(args.title or f"video-{args.video_id}", args.out, skip_id=args.skip_id)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
