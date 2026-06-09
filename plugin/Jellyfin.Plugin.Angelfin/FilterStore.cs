using System.Text.Json;
using Jellyfin.Plugin.Angelfin.Model;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Model.Entities;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Angelfin;

/// <summary>
/// Loads Angelfin filter sets from disk and matches them to library items.
/// Matching strategy (best-effort, in priority order):
///   1. IMDb/TMDb id match.
///   2. Title + year match.
/// then validates the release timeline against the item runtime within tolerance.
/// </summary>
public class FilterStore
{
    private readonly ILogger<FilterStore> _logger;

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNameCaseInsensitive = true
    };

    public FilterStore(ILogger<FilterStore> logger)
    {
        _logger = logger;
    }

    private static string FilterDirectory =>
        Plugin.Instance?.Configuration.FilterDirectory ?? "/config/angelfin/filters";

    /// <summary>
    /// Finds the best matching filter set for a library item, or null if none.
    /// </summary>
    public FilterSet? FindForItem(BaseItem item)
    {
        var dir = FilterDirectory;
        if (!Directory.Exists(dir))
        {
            _logger.LogDebug("Angelfin filter directory {Dir} does not exist", dir);
            return null;
        }

        var imdb = item.GetProviderId("Imdb");
        var tmdb = item.GetProviderId("Tmdb");
        var itemRuntimeMs = item.RunTimeTicks.HasValue
            ? item.RunTimeTicks.Value / 10_000
            : (long?)null;
        var tolerance = Plugin.Instance?.Configuration.RuntimeToleranceMs ?? 2000;

        FilterSet? titleMatch = null;

        foreach (var path in Directory.EnumerateFiles(dir, "*.json", SearchOption.AllDirectories))
        {
            FilterSet? set;
            try
            {
                using var stream = File.OpenRead(path);
                set = JsonSerializer.Deserialize<FilterSet>(stream, JsonOptions);
            }
            catch (Exception ex)
            {
                _logger.LogWarning(ex, "Failed to parse Angelfin filter file {Path}", path);
                continue;
            }

            if (set is null)
            {
                continue;
            }

            var idMatch =
                (!string.IsNullOrEmpty(imdb) && set.Ids?.Imdb == imdb) ||
                (!string.IsNullOrEmpty(tmdb) && set.Ids?.Tmdb == tmdb);

            var nameMatch =
                string.Equals(set.Title, item.Name, StringComparison.OrdinalIgnoreCase) &&
                (set.Year is null || set.Year == item.ProductionYear);

            if (!idMatch && !nameMatch)
            {
                continue;
            }

            // Validate the timeline if we know the item runtime.
            if (itemRuntimeMs is not null && set.Release.RuntimeMs > 0)
            {
                var diff = Math.Abs(set.Release.RuntimeMs - itemRuntimeMs.Value);
                if (diff > tolerance)
                {
                    _logger.LogInformation(
                        "Angelfin filter {File} runtime mismatch ({Diff}ms > {Tol}ms) for {Item}; skipping",
                        Path.GetFileName(path), diff, tolerance, item.Name);
                    continue;
                }
            }

            if (idMatch)
            {
                return set; // strongest match wins immediately
            }

            titleMatch ??= set;
        }

        return titleMatch;
    }
}
