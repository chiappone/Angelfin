# Angelfin: VidAngel Content Filtering Research & Jellyfin Design Brief

*Research compiled June 2026*

## 1. How VidAngel filtering works

### The core idea
VidAngel is essentially a smart, pre-programmed remote. It does **not** edit or store the video. It sits between the viewer and the playing video and, in real time, **mutes** audio or **skips** video segments based on time-coded filter data the viewer has chosen to apply. The underlying movie file is never altered.

Two filter actions:
- **Mute** (sound icon) — audio is silenced over a time range (used for profanity).
- **Skip** (movie-camera icon) — playback jumps past a video range (used for violence, nudity, etc.).

### Filter data model
For each title, VidAngel's team manually builds a filter set — a list of tagged time ranges. Each entry has roughly: start time, end time, action (mute/skip), category, and a label (e.g. the specific word or what the scene contains). New titles are added weekly; they currently cover 20,000+ movies and TV shows.

### Categories
Five top-level categories, each with granular sub-toggles:
1. **Language** — blasphemy, profanity, crude, discriminatory, sexual.
2. **Sex / Nudity / Immodesty**
3. **Violence / Blood / Gore**
4. **Alcohol / Drug use**
5. **Miscellaneous**

Granularity matters: users can filter an entire category (all profanity), a specific word, or even a single instance of a word. This is the key UX feature to replicate.

### Current (post-2022) delivery model
After losing in court (see §2), VidAngel relaunched as an **overlay on the user's own streaming subscriptions** (Netflix, Prime Video, Apple TV+, Paramount+, Peacock). It links to your existing accounts and applies the mute/skip filter layer in real time as the licensed app/service plays the video. It never decrypts or copies the studio's file. Note: under settlement terms it **cannot** filter Disney, Lucasfilm, Warner Bros., or 20th Century Fox content.

### The hard technical problem: synchronization
Filters are just time ranges, so they only work if the timeline matches the exact video version. ClearPlay holds a patent on "Synchronizing Filter Metadata with a Multimedia Presentation" precisely because different releases (theatrical vs. extended, regional cuts, different framerates, ad breaks) shift timecodes. **For Angelfin this is the central engineering risk** — a filter built against one file release will be off by seconds (or minutes) against another. You need either per-release filter sets or an alignment/anchoring mechanism (audio fingerprint, chapter markers, or scene detection to re-anchor offsets).

## 2. Legal model — read this before building

VidAngel's legality rests entirely on the **Family Movie Act of 2005 (FMA)**, part of the Family Entertainment and Copyright Act. The FMA legalizes real-time filtering of "limited portions" during private home viewing **from an authorized copy**, where no fixed altered copy is created.

VidAngel **lost** its first model. The Ninth Circuit (Aug 2017) and a 2019 summary judgment ruled against it because VidAngel:
- **Decrypted** the discs (a DMCA §1201 anti-circumvention violation, which the FMA does *not* excuse), and
- Made and **stored a full permanent copy** on its servers before streaming.

The court read the FMA narrowly: filtering must be **"from" an authorized copy**, not "starting from" one. ClearPlay, by contrast, has stayed legal by never decrypting or copying — it filters playback of media the user already owns/streams legitimately.

**Implications for Angelfin:**
- Filtering self-hosted media you **legally own** (your own ripped/purchased files in your own Jellyfin library) for **private home viewing** is the FMA's intended use case and is the safest footing — analogous to ClearPlay.
- Do **not** decrypt copyrighted discs, strip DRM, or distribute decrypted copies. That's the DMCA §1201 line VidAngel crossed.
- Distribute **filter data only** (time-coded metadata), never the video. Filter files describing a copyrighted work are far lower risk than redistributing content.
- This is informational, not legal advice — worth a consult with an IP attorney before any public release, especially anything touching DRM-protected sources.

## 3. Jellyfin: what's available to build on

### Media Segments API (Jellyfin 10.10, 2024)
Jellyfin shipped a **server-side Media Segments API** — exactly the primitive Angelfin needs. A segment has `StartPositionTicks`, `EndPositionTicks`, and `Type`. Defined segment types include **SKIP, MUTE, SCENE_MARKER, COMMERCIAL_BREAK, INTRO, OUTRO**. Segments are provided by plugins (this is how the popular **Intro Skipper** plugin works).

### The big gap: MUTE is defined but not implemented
As of 10.10, **skipping works** (web client, and Android TV since then) but **there is no working muting action** — `MUTE` exists in the type enum but clients don't yet act on it. There is an open Jellyfin feature request specifically for a muting API to enable content-filtering plugins. This means:
- **Skip-only filtering can be built today** as a Jellyfin plugin that injects SKIP segments.
- **Mute filtering (essential for profanity, the most common filter)** requires either upstream Jellyfin client work, or a custom client/web-UI fork that listens for MUTE segments and drops audio volume to zero over the range.

### Existing reference plugins
- **Intro Skipper** — most-installed plugin; detects and injects skip segments. Best architectural reference.
- **JellyfinSkippers** — lets you define skip lists keyed to media items.
- Chapter-based segment plugin — uses chapter names to mark intros.

## 4. Suggested Angelfin architecture

A pragmatic v1, staying on safe legal ground (filter user-owned library media, distribute metadata only):

**Components**
1. **Filter store** — JSON filter sets per title/release. Schema per entry: `{ start, end, action: "mute"|"skip", category, subcategory, label, severity }`. Key each set to a content hash / release identifier to address the sync problem.
2. **Jellyfin server plugin** — reads the active user's category preferences, loads the matching filter set, and registers SKIP segments via the Media Segments API. Maps category toggles → which entries are active.
3. **Mute handling (the gap)** — until Jellyfin has a native mute action, ship a thin web-client script or client patch that watches playback position against MUTE ranges and zeroes audio. Track the upstream muting-API request.
4. **Preference UI** — the VidAngel-style category tree with per-category, per-word, and per-instance granularity.
5. **Filter authoring tool** — to create/time filter sets (manual scrubbing first; later assist with speech-to-text for profanity timing and scene detection for video).

**De-risking the sync problem early:** start by supporting only files in the user's own library where you control/measure the exact timeline. Use audio fingerprinting or chapter anchors to map a community filter set onto a user's specific file rather than assuming identical timecodes.

**Build order**
1. Skip-only plugin against the 10.10 Media Segments API (proves the pipeline).
2. Filter schema + authoring tool + a few hand-made filter sets.
3. Category-preference UI.
4. Mute support (custom client/web layer).
5. Community filter sharing (metadata only) + per-release sync/alignment.

## Sources

- [What is VidAngel and how does it work? – VidAngel](https://help.vidangel.com/hc/en-us/articles/360055415812-What-is-VidAngel-and-how-does-it-work)
- [How does VidAngel filter objectionable content? – Stephen Follows](https://stephenfollows.com/p/vidangel-filter-objectionable-content-from-movies)
- [What filter options do you provide? – VidAngel](https://help.vidangel.com/hc/en-us/articles/360055496752-What-Filters-options-do-you-provide)
- [Choose Filters to apply – VidAngel](https://help.vidangel.com/hc/en-us/articles/360055408672-Choose-Filters-to-apply)
- [VidAngel – Wikipedia](https://en.wikipedia.org/wiki/VidAngel)
- [FAQ: What streaming services work with VidAngel? – VidAngel Blog](https://blog.vidangel.com/faq-what-streaming-services-work-with-vidangel/)
- [9th Circuit's VidAngel decision – Thompson Coburn LLP](https://www.thompsoncoburn.com/insights/9th-circuits-vidangel-decision-vindicates-lawful-video-filtering-service/)
- [Disney v. VidAngel: DMCA vs. Family Movie Act – Gerard Fox Law](https://www.gerardfoxlaw.com/news/thought-leadership/disney-v-vidangel-the-intersection-between-the-digital-millennium-copyright)
- [Ninth Circuit affirms injunction against VidAngel – CDAS LLP](https://cdas.com/ninth-circuit-affirms-injunction-vidangels/)
- [Synchronizing Filter Metadata with a Multimedia Presentation (ClearPlay patent)](https://www.freepatentsonline.com/y2019/0141104.html)
- [Media segments | Jellyfin docs](https://jellyfin.org/docs/general/server/metadata/media-segments/)
- [Jellyfin 10.10.0 release notes](https://jellyfin.org/posts/jellyfin-release-10.10.0/)
- [API Support for Muting Media for Content Filtering – Jellyfin Feature Requests](https://features.jellyfin.org/posts/3396/api-support-for-muting-media-for-content-filtering-plugin-support)
- [Core Segment Skipping Proposal – jellyfin-meta Discussion #30](https://github.com/jellyfin/jellyfin-meta/discussions/30)
- [Intro Skipper plugin – GitHub](https://github.com/intro-skipper/intro-skipper)
