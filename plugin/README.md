# Jellyfin.Plugin.Angelfin

VidAngel-style content filtering for a self-hosted Jellyfin server. Applies time-coded
**mute** and **skip** filters to media you already own. Distributes **filter metadata
only** — never video.

## How it works

```
filter sets (*.json on server)
        │
        ▼
   FilterStore ──── matches a set to a library item (IMDb/TMDb id, else title+year)
        │                and validates runtime against release.runtimeMs
        ├──────────────► AngelfinSegmentProvider  → SKIP filters → Media Segments API
        │                                            (segment-aware clients jump past them)
        └──────────────► AngelfinController         → full set (mute + skip) over REST
                                                      GET /Angelfin/Filters/{itemId}
                                                      (custom client zeroes audio over mutes)
```

## The mute limitation (read this)

Jellyfin 10.10's Media Segments API has **no mute action**, and its segment type
vocabulary has no generic "skip" either — so:

- **Skip** filters are mapped onto the closest shipped segment type so segment-aware
  clients (web, Android TV) will offer to jump them.
- **Mute** filters cannot be enforced by the core today. They are served by
  `AngelfinController` for a **custom web-client script or patched client** to apply by
  dropping audio volume to zero over each range.

Track the upstream muting-API request on features.jellyfin.org. When it lands, move mute
enforcement into a provider and drop the custom client.

## Layout

| File | Purpose |
|------|---------|
| `Plugin.cs` | Plugin entry point + config page registration |
| `Configuration/PluginConfiguration.cs` | Server settings (filter dir, categories, severity) |
| `Configuration/configPage.html` | Dashboard settings UI |
| `Model/FilterModels.cs` | C# types mirroring the filter JSON schema |
| `FilterStore.cs` | Loads filter sets, matches them to library items |
| `AngelfinSegmentProvider.cs` | Emits skip segments via Media Segments API |
| `Api/AngelfinController.cs` | REST endpoint serving full filter sets |
| `PluginServiceRegistrator.cs` | DI registration |
| `build.yaml` | Jellyfin plugin build manifest |

Filter set schema lives in `../filter-format/angelfin-filter.schema.json`.

## Building

Requires the .NET 8 SDK and the public Jellyfin NuGet packages (`Jellyfin.Controller`,
`Jellyfin.Model`, 10.10.x).

```bash
dotnet restore
dotnet build -c Release
```

Copy the resulting `Jellyfin.Plugin.Angelfin.dll` into your server's
`plugins/Angelfin/` directory and restart Jellyfin, or package with the
[jellyfin-plugin packaging tooling](https://github.com/jellyfin/jellyfin-plugin-template).

> Status: scaffold. APIs are written against the Jellyfin 10.10 plugin surface but
> namespaces/signatures should be confirmed against the exact SDK version you target.

## Per-user filtering (client script)

Jellyfin's Media Segments are **global** — one set per item, shared by all users — so
true per-user control can't go through the segment API. It happens at playback in the
client, which is also where muting has to happen. Both are delivered by one injectable
script.

**Endpoints**

| Route | Purpose |
|-------|---------|
| `GET /Angelfin/Active/{itemId}?userId=` | ranges to enforce for that user (gated by their prefs) |
| `GET /Angelfin/Preferences?userId=` | a user's saved prefs (or defaults) |
| `POST /Angelfin/Preferences` | upsert a user's prefs (`UserPreference` JSON) |
| `GET /Angelfin/client.js` | the injectable playback script (anonymous) |

**Install the script** — add this to the web client via the **JellyfinEnhanced** /
**File Transformation** custom-JS feature (both already installed), or to `index.html`:

```html
<script defer src="/Angelfin/client.js"></script>
```

It adds a floating 🛡️ button so each user sets their own categories, severity, and
mute/skip toggles (stored server-side by user id). During playback it fetches that
user's active ranges, mutes audio over mute ranges, and seeks past skip ranges.

**Global vs per-user:** if you rely on the per-user script, turn **off**
`EmitGlobalSegments` in plugin settings so the global Media Segments don't also auto-skip
for everyone (avoids double-handling). Leave it on for clients that can't run the script
(e.g. Android TV), which then get the server-wide skip set.

Because it runs in the browser, this is a **soft** filter — fine for a household, not a
hardened parental-control boundary (a technical user can bypass client-side JS).

## Legal

Intended for filtering media you legally own, for private home viewing — the use case
the U.S. Family Movie Act of 2005 contemplates. Do **not** decrypt DRM-protected
sources or redistribute video. See `../vidangel-research.md` for the full legal context.
This is not legal advice.
