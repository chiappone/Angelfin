using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Angelfin.Model;

/// <summary>
/// Per-user filtering preferences. Keyed by Jellyfin user id.
/// Enforced client-side at playback, so this is a soft filter, not a security boundary.
/// </summary>
public class UserPreference
{
    [JsonPropertyName("userId")]
    public string UserId { get; set; } = string.Empty;

    [JsonPropertyName("mute")]
    public bool Mute { get; set; } = true;

    [JsonPropertyName("skip")]
    public bool Skip { get; set; } = true;

    [JsonPropertyName("severityThreshold")]
    public int SeverityThreshold { get; set; } = 1;

    [JsonPropertyName("filterLanguage")]
    public bool FilterLanguage { get; set; } = true;

    [JsonPropertyName("filterSexNudity")]
    public bool FilterSexNudity { get; set; } = true;

    [JsonPropertyName("filterViolence")]
    public bool FilterViolence { get; set; } = true;

    [JsonPropertyName("filterSubstances")]
    public bool FilterSubstances { get; set; }

    [JsonPropertyName("filterMisc")]
    public bool FilterMisc { get; set; }

    /// <summary>Default preferences for a user who hasn't configured anything yet.</summary>
    public static UserPreference Default(string userId) => new() { UserId = userId };

    public bool CategoryEnabled(string category) => category switch
    {
        "language" => FilterLanguage,
        "sexNudity" => FilterSexNudity,
        "violence" => FilterViolence,
        "substances" => FilterSubstances,
        "misc" => FilterMisc,
        _ => false
    };

    public bool ActionEnabled(string action) => action switch
    {
        "mute" => Mute,
        "skip" => Skip,
        _ => false
    };
}
