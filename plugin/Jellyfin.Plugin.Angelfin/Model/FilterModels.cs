using System.Text.Json.Serialization;

namespace Jellyfin.Plugin.Angelfin.Model;

/// <summary>
/// In-memory representation of an Angelfin filter set (see filter-format/angelfin-filter.schema.json).
/// </summary>
public class FilterSet
{
    [JsonPropertyName("schemaVersion")]
    public string SchemaVersion { get; set; } = "1.0";

    [JsonPropertyName("title")]
    public string Title { get; set; } = string.Empty;

    [JsonPropertyName("year")]
    public int? Year { get; set; }

    [JsonPropertyName("mediaType")]
    public string MediaType { get; set; } = "movie";

    [JsonPropertyName("episode")]
    public EpisodeRef? Episode { get; set; }

    [JsonPropertyName("ids")]
    public ExternalIds? Ids { get; set; }

    [JsonPropertyName("release")]
    public ReleaseInfo Release { get; set; } = new();

    [JsonPropertyName("filters")]
    public List<FilterEntry> Filters { get; set; } = new();
}

public class EpisodeRef
{
    [JsonPropertyName("series")]
    public string? Series { get; set; }

    [JsonPropertyName("season")]
    public int Season { get; set; }

    [JsonPropertyName("episode")]
    public int Episode { get; set; }
}

public class ExternalIds
{
    [JsonPropertyName("imdb")]
    public string? Imdb { get; set; }

    [JsonPropertyName("tmdb")]
    public string? Tmdb { get; set; }

    [JsonPropertyName("tvdb")]
    public string? Tvdb { get; set; }
}

public class ReleaseInfo
{
    [JsonPropertyName("label")]
    public string Label { get; set; } = string.Empty;

    [JsonPropertyName("runtimeMs")]
    public long RuntimeMs { get; set; }

    [JsonPropertyName("fps")]
    public double? Fps { get; set; }

    [JsonPropertyName("contentHash")]
    public string? ContentHash { get; set; }
}

public class FilterEntry
{
    [JsonPropertyName("id")]
    public string Id { get; set; } = string.Empty;

    [JsonPropertyName("startMs")]
    public long StartMs { get; set; }

    [JsonPropertyName("endMs")]
    public long EndMs { get; set; }

    /// <summary>"mute" or "skip".</summary>
    [JsonPropertyName("action")]
    public string Action { get; set; } = "mute";

    /// <summary>language | sexNudity | violence | substances | misc.</summary>
    [JsonPropertyName("category")]
    public string Category { get; set; } = "misc";

    [JsonPropertyName("subcategory")]
    public string? Subcategory { get; set; }

    [JsonPropertyName("severity")]
    public int Severity { get; set; } = 1;

    [JsonPropertyName("label")]
    public string? Label { get; set; }

    [JsonPropertyName("fadeMs")]
    public int FadeMs { get; set; }
}
