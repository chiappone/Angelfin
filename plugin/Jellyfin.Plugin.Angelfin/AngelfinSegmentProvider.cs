using Jellyfin.Database.Implementations.Enums;
using Jellyfin.Plugin.Angelfin.Model;
using MediaBrowser.Controller.Entities;
using MediaBrowser.Controller.Entities.Movies;
using MediaBrowser.Controller.Entities.TV;
using MediaBrowser.Controller.Library;
using MediaBrowser.Controller.MediaSegments;
using MediaBrowser.Model;
using MediaBrowser.Model.MediaSegments;
using Microsoft.Extensions.Logging;

namespace Jellyfin.Plugin.Angelfin;

/// <summary>
/// Feeds Angelfin "skip" filters into Jellyfin's Media Segments API (10.10+).
///
/// IMPORTANT LIMITATION: Jellyfin 10.10's MediaSegmentType vocabulary does not yet
/// include a generic "skip" or "mute" action, and there is no client mute action at all.
/// We therefore map skip filters onto the closest existing type so that segment-aware
/// clients will offer to jump past them. MUTE filters are NOT served here - they are
/// delivered via AngelfinController for a custom client/web layer to enforce.
/// Track upstream: features.jellyfin.org muting-API request.
/// </summary>
public class AngelfinSegmentProvider : IMediaSegmentProvider
{
    private readonly ILibraryManager _libraryManager;
    private readonly FilterStore _store;
    private readonly ILogger<AngelfinSegmentProvider> _logger;

    public AngelfinSegmentProvider(
        ILibraryManager libraryManager,
        FilterStore store,
        ILogger<AngelfinSegmentProvider> logger)
    {
        _libraryManager = libraryManager;
        _store = store;
        _logger = logger;
    }

    public string Name => "Angelfin";

    public ValueTask<bool> Supports(BaseItem item)
        => ValueTask.FromResult(item is Movie or Episode);

    public Task<IReadOnlyList<MediaSegmentDto>> GetMediaSegments(
        MediaSegmentGenerationRequest request,
        CancellationToken cancellationToken)
    {
        var results = new List<MediaSegmentDto>();
        var item = _libraryManager.GetItemById(request.ItemId);
        if (item is null)
        {
            return Task.FromResult<IReadOnlyList<MediaSegmentDto>>(results);
        }

        var set = _store.FindForItem(item);
        if (set is null)
        {
            return Task.FromResult<IReadOnlyList<MediaSegmentDto>>(results);
        }

        var cfg = Plugin.Instance!.Configuration;

        if (!cfg.EmitGlobalSegments)
        {
            return Task.FromResult<IReadOnlyList<MediaSegmentDto>>(results);
        }

        if (!Enum.TryParse<MediaSegmentType>(cfg.SkipSegmentType, true, out var segmentType))
        {
            segmentType = MediaSegmentType.Commercial;
        }

        foreach (var f in set.Filters)
        {
            // Only skip filters become segments; mutes go through the API/controller.
            if (!string.Equals(f.Action, "skip", StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            if (!CategoryEnabled(cfg, f.Category))
            {
                continue;
            }

            if (cfg.EnableSeverityThreshold && f.Severity < cfg.SeverityThreshold)
            {
                continue;
            }

            results.Add(new MediaSegmentDto
            {
                ItemId = request.ItemId,
                StartTicks = f.StartMs * 10_000,
                EndTicks = f.EndMs * 10_000,
                Type = segmentType
            });
        }

        _logger.LogInformation(
            "Angelfin produced {Count} skip segment(s) for {Item}", results.Count, item.Name);

        return Task.FromResult<IReadOnlyList<MediaSegmentDto>>(results);
    }

    private static bool CategoryEnabled(Configuration.PluginConfiguration cfg, string category) => category switch
    {
        "language" => cfg.FilterLanguage,
        "sexNudity" => cfg.FilterSexNudity,
        "violence" => cfg.FilterViolence,
        "substances" => cfg.FilterSubstances,
        "misc" => cfg.FilterMisc,
        _ => false
    };
}
