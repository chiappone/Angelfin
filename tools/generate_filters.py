#!/usr/bin/env python3
"""
Angelfin filter generator.

Walks a media library, pulls each title's subtitle track (sidecar or embedded),
classifies the cues, and writes an Angelfin filter JSON per title.

Two classifiers:
  - wordlist : fast, offline. Categorized profanity dictionary -> mute ranges.
  - llm      : context-aware. Sends cues to an LLM which flags language (mute)
               and audible/annotated violence or sexual content (skip, review-flagged).

Subtitles are dialogue, not a description of the screen: language muting is reliable,
visual skips are only caught when a sound cue (SDH) or telling dialogue is present.
Purely visual nudity/gore will not appear here -- that needs a frame-level vision pass.

Runs where the media lives (e.g. your Jellyfin server). Output JSON is dropped in
--out; copy it to the plugin's filter directory (default /config/angelfin/filters).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

VIDEO_EXTS = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".webm"}
SUB_EXTS = [".srt", ".vtt", ".ass", ".ssa"]

# ---- Minimal categorized profanity list for wordlist mode. Extend freely. ----
# category -> { severity: [words] }  (matched case-insensitive, whole-word)
WORDLIST = {
    "language": {
        5: ["fuck", "motherfucker", "cunt"],
        4: ["shit", "bullshit", "asshole", "bitch", "goddamn", "jesus christ", "god damn"],
        3: ["bastard", "dick", "piss", "prick", "douche"],
        2: ["damn", "hell", "crap", "ass"],
    }
}


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def find_tool(name, env_var):
    """Locate ffmpeg/ffprobe, preferring an explicit env override, then jellyfin's build."""
    if os.environ.get(env_var):
        return os.environ[env_var]
    jf = f"/usr/lib/jellyfin-ffmpeg/{name}"
    if os.path.exists(jf):
        return jf
    return name


FFMPEG = None
FFPROBE = None


def ffprobe_json(path):
    r = run([FFPROBE, "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(path)])
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return None


def parse_title_year(path: Path):
    """Pull 'Title (Year)' from the folder name, then the file name."""
    for candidate in (path.parent.name, path.stem):
        m = re.match(r"^(?P<title>.+?)\s*\((?P<year>(?:19|20)\d{2})\)", candidate)
        if m:
            return m.group("title").strip(), int(m.group("year"))
    # fall back: strip release junk from the stem
    title = re.split(r"\b(?:1080p|720p|2160p|WEBDL|WEBRip|BluRay|x264|x265)\b",
                     path.stem, 1, flags=re.I)[0]
    title = re.sub(r"[._]", " ", title).strip(" -")
    return title, None


def srt_time_to_ms(t):
    t = t.strip().replace(".", ",")
    m = re.match(r"(\d+):(\d+):(\d+),(\d+)", t)
    if not m:
        return None
    h, mn, s, ms = (int(x) for x in m.groups())
    return ((h * 60 + mn) * 60 + s) * 1000 + ms


def parse_srt(text):
    """Return list of {start, end, text} from SRT (or VTT, which is close enough)."""
    text = text.replace("\r\n", "\n").replace("﻿", "")
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = [l for l in block.splitlines() if l.strip()]
        if not lines:
            continue
        # find the timing line
        timing = next((l for l in lines if "-->" in l), None)
        if not timing:
            continue
        start_s, _, end_s = timing.partition("-->")
        start, end = srt_time_to_ms(start_s), srt_time_to_ms(end_s)
        if start is None or end is None:
            continue
        body = " ".join(l for l in lines if "-->" not in l and not l.strip().isdigit())
        body = re.sub(r"<[^>]+>", "", body).strip()
        if body:
            cues.append({"start": start, "end": end, "text": body})
    return cues


def get_subtitle_cues(path: Path, probe, lang):
    """Sidecar subtitle if present, else extract first matching embedded text sub."""
    for ext in SUB_EXTS:
        side = path.with_suffix(ext)
        if side.exists():
            return parse_srt(side.read_text(encoding="utf-8", errors="ignore"))
    # embedded
    subs = [s for s in (probe or {}).get("streams", []) if s.get("codec_type") == "subtitle"]
    text_subs = [s for s in subs if s.get("codec_name") in
                 ("subrip", "ass", "ssa", "mov_text", "webvtt")]
    if not text_subs:
        return []
    chosen = next((s for s in text_subs
                   if s.get("tags", {}).get("language", "").lower().startswith(lang)),
                  text_subs[0])
    idx = chosen["index"]
    with tempfile.NamedTemporaryFile(suffix=".srt", delete=False) as tmp:
        out = tmp.name
    try:
        r = run([FFMPEG, "-y", "-i", str(path), "-map", f"0:{idx}", out])
        if r.returncode != 0 or not os.path.getsize(out):
            return []
        return parse_srt(Path(out).read_text(encoding="utf-8", errors="ignore"))
    finally:
        if os.path.exists(out):
            os.remove(out)


# ----------------------------- classifiers ---------------------------------

def classify_wordlist(cues, pad):
    entries = []
    n = 0
    for c in cues:
        low = c["text"].lower()
        for cat, by_sev in WORDLIST.items():
            for sev, words in by_sev.items():
                for w in words:
                    if re.search(r"\b" + re.escape(w) + r"\b", low):
                        n += 1
                        entries.append({
                            "id": f"lang-{n:04d}",
                            "startMs": max(0, c["start"] - pad),
                            "endMs": c["end"] + pad,
                            "action": "mute",
                            "category": cat,
                            "subcategory": "profanity",
                            "severity": sev,
                            "label": w,
                            "fadeMs": 40,
                        })
                        break  # one hit per cue per category is enough
    return entries


LLM_SYSTEM = """You classify subtitle cues for a family content filter.
For each cue that contains objectionable content, output an object. Rules:
- Spoken profanity/blasphemy/slurs -> action "mute", category "language".
- A sound cue like [gunshots], [screaming], [moaning], or dialogue that clearly
  indicates on-screen violence or sexual activity -> action "skip" and set "review": true
  (timing is approximate; a human should confirm).
- Categories: language, sexNudity, violence, substances, misc.
- severity is 1 (mild) to 5 (severe).
- "label" is the trigger word or a 3-5 word scene description.
Return ONLY a JSON array of objects: {"i": <cue index>, "category", "subcategory",
"action", "severity", "label", "review"}. Omit cues with nothing objectionable. No prose."""


def llm_call(model, cues_chunk, api_key, base_url):
    payload = {
        "model": model,
        "max_tokens": 4096,
        "system": LLM_SYSTEM,
        "messages": [{
            "role": "user",
            "content": "Classify these cues:\n" + json.dumps(
                [{"i": i, "t": c["text"]} for i, c in cues_chunk], ensure_ascii=False),
        }],
    }
    req = urllib.request.Request(
        base_url.rstrip("/") + "/v1/messages",
        data=json.dumps(payload).encode(),
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
    text = "".join(b.get("text", "") for b in data.get("content", []))
    m = re.search(r"\[.*\]", text, re.S)
    return json.loads(m.group(0)) if m else []


def classify_llm(cues, pad, model, api_key, base_url, chunk=120):
    indexed = list(enumerate(cues))
    entries, n = [], 0
    for start in range(0, len(indexed), chunk):
        part = indexed[start:start + chunk]
        try:
            flags = llm_call(model, part, api_key, base_url)
        except Exception as e:                                  # noqa: BLE001
            print(f"    ! LLM chunk failed ({e}); skipping", file=sys.stderr)
            continue
        for f in flags:
            i = f.get("i")
            if not isinstance(i, int) or i >= len(cues):
                continue
            c = cues[i]
            n += 1
            action = f.get("action", "mute")
            review = f.get("review", action == "skip")
            label = f.get("label", "")
            entries.append({
                "id": f"llm-{n:04d}",
                "startMs": max(0, c["start"] - (pad if action == "mute" else 0)),
                "endMs": c["end"] + (pad if action == "mute" else 0),
                "action": action,
                "category": f.get("category", "misc"),
                "subcategory": f.get("subcategory", ""),
                "severity": int(f.get("severity", 3)),
                "label": ("[REVIEW] " + label) if review else label,
                "fadeMs": 40 if action == "mute" else 0,
            })
    return entries


# ------------------------------- driver ------------------------------------

def process_file(path: Path, args):
    probe = ffprobe_json(path)
    title, year = parse_title_year(path)
    runtime_ms = 0
    if probe and probe.get("format", {}).get("duration"):
        runtime_ms = int(float(probe["format"]["duration"]) * 1000)

    cues = get_subtitle_cues(path, probe, args.lang)
    if not cues:
        print(f"  - no subtitles: {path.name}")
        return None

    if args.mode == "wordlist":
        entries = classify_wordlist(cues, args.pad)
    else:
        entries = classify_llm(cues, args.pad, args.model, args.api_key, args.base_url)

    fset = {
        "schemaVersion": "1.0",
        "title": title,
        "mediaType": "movie",
        "release": {"label": "auto", "runtimeMs": runtime_ms},
        "source": {"author": f"angelfin-generator/{args.mode}"},
        "filters": entries,
    }
    if year:
        fset["year"] = year

    safe = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_") or "title"
    outpath = Path(args.out) / f"{safe}{('_' + str(year)) if year else ''}.json"
    if args.dry_run:
        print(f"  = {path.name}: {len(entries)} filters ({len(cues)} cues) -> {outpath.name} [dry-run]")
    else:
        outpath.write_text(json.dumps(fset, indent=2))
        print(f"  = {path.name}: {len(entries)} filters ({len(cues)} cues) -> {outpath.name}")
    return outpath


def main():
    global FFMPEG, FFPROBE
    ap = argparse.ArgumentParser(description="Generate Angelfin filter sets from subtitles.")
    ap.add_argument("library", help="Directory to scan for video files")
    ap.add_argument("--out", default="./angelfin-filters", help="Output directory for filter JSON")
    ap.add_argument("--mode", choices=["wordlist", "llm"], default="wordlist")
    ap.add_argument("--pad", type=int, default=120, help="ms of padding around mute ranges")
    ap.add_argument("--lang", default="en", help="preferred subtitle language prefix")
    ap.add_argument("--model", default="claude-sonnet-4-6", help="LLM model (llm mode)")
    ap.add_argument("--base-url", default="https://api.anthropic.com", help="LLM API base URL")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    FFMPEG = find_tool("ffmpeg", "ANGELFIN_FFMPEG")
    FFPROBE = find_tool("ffprobe", "ANGELFIN_FFPROBE")
    args.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if args.mode == "llm" and not args.api_key:
        sys.exit("llm mode needs ANTHROPIC_API_KEY in the environment.")

    os.makedirs(args.out, exist_ok=True)
    files = sorted(p for p in Path(args.library).rglob("*") if p.suffix.lower() in VIDEO_EXTS)
    if not files:
        sys.exit(f"No video files found under {args.library}")

    print(f"Scanning {len(files)} file(s) in {args.mode} mode -> {args.out}")
    made = 0
    for f in files:
        try:
            if process_file(f, args):
                made += 1
        except Exception as e:                                  # noqa: BLE001
            print(f"  ! {f.name}: {e}", file=sys.stderr)
    print(f"Done. Wrote {made} filter set(s).")


if __name__ == "__main__":
    main()
