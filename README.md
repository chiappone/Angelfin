# Angelfin

A VidAngel-style content filter plugin for Jellyfin. Filter movies and TV shows for language, sexual content, violence, and more — with native skip support across all Jellyfin clients.

## Features

- **Native skip segments** — uses Jellyfin's Media Segments API (10.10+), works on any client (web, Android TV, Moonfin, etc.)
- **Subtitle-based AI filter generation** — analyzes SDH subtitles with wordlist + LLM for contextual content detection
- **Per-user preferences** — category toggles, severity thresholds, mute/skip control
- **Configurable skip segment type** — maps to Commercial, Outro, or other segment types depending on client support
- **VideoSkip exchange import** — convert community filters from [VideoSkip](https://videoskip.herokuapp.com/exchange/)

## Plugin Architecture

### Server-side (C# Jellyfin Plugin)

- **FilterStore** — reads filter JSON files, matches movies by IMDB/TMDb ID or title+year, validates runtime tolerance
- **AngelfinSegmentProvider** — implements `IMediaSegmentProvider`, emits skip filters as Jellyfin segments
- **AngelfinController** — REST API for per-user filter queries and preferences
- **Plugin configuration** — dashboard page for filter directory, runtime tolerance, segment type, global category toggles

### Client-side (JavaScript)

- **angelfin-client.js** — injected into Jellyfin web UI, provides per-user mute support and settings UI

### Filter Format

JSON files per movie/episode, each containing timed segments with action (mute/skip), category, severity, and labels. See [filter-format/](filter-format/) for the full schema.

```json
{
  "schemaVersion": "1.0",
  "title": "The Matrix",
  "year": 1999,
  "ids": { "imdb": "tt0133093" },
  "filters": [
    {
      "id": "lang-0001",
      "startMs": 124500,
      "endMs": 125100,
      "action": "mute",
      "category": "language",
      "severity": 3,
      "label": "fuck"
    }
  ]
}
```

## Filter Generation Pipeline

1. **Download subtitles** (SRT/VTT) from sources like OpenSubtitles
2. **Wordlist classification** — fast dictionary matching for profanity
3. **LLM analysis** — contextual understanding of scenes (sex, violence, etc.) using subtitle cues including SDH sound descriptions
4. **Deploy** filter JSON to Jellyfin's filter directory

## Tools

- `tools/generate_filters.py` — subtitle extraction + wordlist/LLM filter generation
- `tools/videoskip_to_angelfin.py` — convert VideoSkip exchange filters to Angelfin format

## Installation

1. Copy `plugin/Jellyfin.Plugin.Angelfin/dist/` to your Jellyfin plugins directory
2. Restart Jellyfin
3. Configure filter directory in plugin settings
4. Add filter JSON files

## Requirements

- Jellyfin 10.10+ (Media Segments API)
- .NET 9.0

## License

MIT
