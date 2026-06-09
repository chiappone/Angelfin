# Angelfin filter generator

`generate_filters.py` walks a media library, reads each title's subtitle track, and
writes an Angelfin filter set per title. Run it **on the machine where the media lives**
(your Jellyfin server) — it needs the video files and ffmpeg.

## What it catches

Subtitles are dialogue, not a description of the picture, so coverage differs by category:

- **Language (mutes)** — reliable. The spoken words are in the subtitles.
- **Violence / sexual content (skips)** — only when *audible or annotated*: SDH sound
  cues like `[gunshots]`/`[moaning]`, or telling dialogue. These come out **review-flagged**
  (`[REVIEW]` prefix on the label) because timing is approximate.
- **Silent visual nudity/gore** — not detectable from subtitles at all. Needs a future
  frame-level vision pass.

## Modes

| Mode | Needs | Catches |
|------|-------|---------|
| `wordlist` | nothing (offline) | profanity from a built-in categorized dictionary -> mutes |
| `llm` | `ANTHROPIC_API_KEY` | context-aware language mutes + SDH/dialogue skip candidates (review-flagged) |

## Usage

```bash
# fast, offline, language only
python3 generate_filters.py /media/torrents/movies --out ./angelfin-filters --mode wordlist

# context-aware (language + audible violence/sex candidates)
export ANTHROPIC_API_KEY=sk-...
python3 generate_filters.py /media/torrents/movies --out ./angelfin-filters --mode llm

# preview without writing files
python3 generate_filters.py /media/torrents/movies --mode wordlist --dry-run
```

Then copy the results into the plugin's filter directory and re-scan:

```bash
CONTAINER=$(docker ps --filter name=jellyfin --format '{{.Names}}' | head -1)
docker cp ./angelfin-filters/. "$CONTAINER:/config/angelfin/filters/"
# Dashboard -> Scheduled Tasks -> run "Media Segment Scan"
```

## Options

- `--mode wordlist|llm` — classifier (default `wordlist`).
- `--out DIR` — output directory (default `./angelfin-filters`).
- `--pad MS` — padding added around each mute range (default 120).
- `--lang en` — preferred embedded-subtitle language prefix.
- `--model` — LLM model for `llm` mode (default `claude-sonnet-4-6`).
- `--base-url` — LLM API base (default Anthropic).
- `--dry-run` — report counts, write nothing.

## How it works

1. Finds video files under the library directory.
2. Uses a sidecar subtitle (`.srt/.vtt/.ass`) if present, otherwise extracts the first
   matching embedded text subtitle with ffmpeg. Set `ANGELFIN_FFMPEG` / `ANGELFIN_FFPROBE`
   to override tool paths; it auto-detects `/usr/lib/jellyfin-ffmpeg/` by default.
3. Reads runtime via ffprobe and stamps it into `release.runtimeMs` so the plugin's
   timeline check matches the file (or `0` if unknown, which skips the check).
4. Classifies cues and writes a schema-valid filter set named `Title_Year.json`,
   matched to your library by title + year.

## Caveats

- Auto-generated filters need spot-checking, especially `[REVIEW]`-flagged skips.
- The built-in wordlist is intentionally small — edit `WORDLIST` in the script to taste.
- Subtitle text can differ from spoken audio (clean/SDH subs, missing words). For exact
  word-level muting, a Whisper pass is the future upgrade over subtitle-cue timing.
- Generate filters only for media you own, for private viewing.
