using System.Collections.Generic;
using Jellyfin.Plugin.Angelfin.Model;
using MediaBrowser.Model.Plugins;

namespace Jellyfin.Plugin.Angelfin.Configuration;

/// <summary>
/// Server-wide Angelfin configuration. Per-user category preferences are intended
/// to live client-side / in a future per-user store; this holds global settings.
/// </summary>
public class PluginConfiguration : BasePluginConfiguration
{
    /// <summary>
    /// Directory on the server containing *.angelfin.json filter sets.
    /// </summary>
    public string FilterDirectory { get; set; } = "/config/angelfin/filters";

    /// <summary>
    /// Maximum allowed runtime difference (ms) between a filter set's release.runtimeMs
    /// and the library item's runtime before the set is considered a mismatch.
    /// </summary>
    public int RuntimeToleranceMs { get; set; } = 2000;

    /// <summary>
    /// If true, only emit skip segments whose severity is at or above SeverityThreshold.
    /// </summary>
    public bool EnableSeverityThreshold { get; set; } = false;

    /// <summary>
    /// Minimum severity (1-5) to apply when EnableSeverityThreshold is true.
    /// </summary>
    public int SeverityThreshold { get; set; } = 1;

    /// <summary>
    /// Default-on categories for the GLOBAL skip segments emitted via the Media Segments API.
    /// These apply server-wide to clients that don't run the Angelfin per-user script.
    /// </summary>
    public bool FilterLanguage { get; set; } = true;
    public bool FilterSexNudity { get; set; } = true;
    public bool FilterViolence { get; set; } = true;
    public bool FilterSubstances { get; set; } = false;
    public bool FilterMisc { get; set; } = false;

    /// <summary>
    /// Segment type emitted for skip filters. 10.11 has no generic "skip" type, and
    /// clients only honor certain types: the web client acts on Commercial, but some
    /// native clients (e.g. Moonfin) only act on Intro/Outro. Set to whatever the
    /// clients you use will actually skip. Valid: Commercial, Outro, Intro, Preview, Recap.
    /// </summary>
    public string SkipSegmentType { get; set; } = "Commercial";

    /// <summary>
    /// When true, the plugin emits global skip segments via the Media Segments API
    /// (one set for the whole server). Turn this OFF if you want strictly per-user
    /// filtering via the Angelfin client script, to avoid double-skipping.
    /// </summary>
    public bool EmitGlobalSegments { get; set; } = true;

    /// <summary>
    /// Per-user filtering preferences, keyed by Jellyfin user id.
    /// </summary>
    public List<UserPreference> UserPreferences { get; set; } = new();
}
