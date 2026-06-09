using System.Net.Mime;
using System.Reflection;
using System.Text.Json.Serialization;
using Jellyfin.Plugin.Angelfin.Model;
using MediaBrowser.Controller.Library;
using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.Mvc;

namespace Jellyfin.Plugin.Angelfin.Api;

/// <summary>
/// Angelfin REST API.
///
///   GET  /Angelfin/Filters/{itemId}        - raw matched filter set (debug).
///   GET  /Angelfin/Active/{itemId}?userId= - ranges to enforce for a given user.
///   GET  /Angelfin/Preferences?userId=     - a user's preferences (or defaults).
///   POST /Angelfin/Preferences             - upsert a user's preferences.
///   GET  /Angelfin/client.js               - the injectable playback script (anonymous).
/// </summary>
[ApiController]
[Authorize]
[Route("Angelfin")]
public class AngelfinController : ControllerBase
{
    private readonly ILibraryManager _libraryManager;
    private readonly FilterStore _store;

    public AngelfinController(ILibraryManager libraryManager, FilterStore store)
    {
        _libraryManager = libraryManager;
        _store = store;
    }

    /// <summary>Raw matched filter set for an item (useful for debugging).</summary>
    [HttpGet("Filters/{itemId}")]
    [Produces(MediaTypeNames.Application.Json)]
    public ActionResult<FilterSet> GetFilters([FromRoute] Guid itemId)
    {
        var item = _libraryManager.GetItemById(itemId);
        if (item is null)
        {
            return NotFound();
        }

        var set = _store.FindForItem(item);
        return set is null ? NotFound() : Ok(set);
    }

    /// <summary>The ranges a given user should have enforced for an item.</summary>
    [HttpGet("Active/{itemId}")]
    [Produces(MediaTypeNames.Application.Json)]
    public ActionResult<IReadOnlyList<ActiveRange>> GetActive([FromRoute] Guid itemId, [FromQuery] string? userId)
    {
        var item = _libraryManager.GetItemById(itemId);
        if (item is null)
        {
            return NotFound();
        }

        var set = _store.FindForItem(item);
        if (set is null)
        {
            return Ok(Array.Empty<ActiveRange>());
        }

        var prefs = GetPrefs(userId ?? string.Empty);
        var ranges = set.Filters
            .Where(f => prefs.ActionEnabled(f.Action)
                        && prefs.CategoryEnabled(f.Category)
                        && f.Severity >= prefs.SeverityThreshold)
            .Select(f => new ActiveRange
            {
                StartMs = f.StartMs,
                EndMs = f.EndMs,
                Action = f.Action,
                Category = f.Category,
                Severity = f.Severity,
                FadeMs = f.FadeMs,
                Label = f.Label
            })
            .OrderBy(r => r.StartMs)
            .ToArray();

        return Ok(ranges);
    }

    /// <summary>Get a user's preferences, or defaults if none saved.</summary>
    [HttpGet("Preferences")]
    [Produces(MediaTypeNames.Application.Json)]
    public ActionResult<UserPreference> GetPreferences([FromQuery] string? userId)
        => Ok(GetPrefs(userId ?? string.Empty));

    /// <summary>Create or update a user's preferences.</summary>
    [HttpPost("Preferences")]
    [Consumes(MediaTypeNames.Application.Json)]
    public ActionResult SavePreferences([FromBody] UserPreference prefs)
    {
        if (string.IsNullOrWhiteSpace(prefs.UserId))
        {
            return BadRequest("userId is required");
        }

        var plugin = Plugin.Instance!;
        var cfg = plugin.Configuration;
        cfg.UserPreferences.RemoveAll(p => p.UserId == prefs.UserId);
        cfg.UserPreferences.Add(prefs);
        plugin.SaveConfiguration();
        return NoContent();
    }

    /// <summary>Serve the injectable playback script. Anonymous so a &lt;script src&gt; can load it.</summary>
    [HttpGet("client.js")]
    [AllowAnonymous]
    public ActionResult GetClientScript()
    {
        var asm = typeof(Plugin).Assembly;
        var resource = $"{typeof(Plugin).Namespace}.Web.angelfin-client.js";
        var stream = asm.GetManifestResourceStream(resource);
        if (stream is null)
        {
            return NotFound();
        }

        return File(stream, "application/javascript");
    }

    private static UserPreference GetPrefs(string userId)
    {
        var stored = Plugin.Instance?.Configuration.UserPreferences
            .FirstOrDefault(p => p.UserId == userId);
        return stored ?? UserPreference.Default(userId);
    }

    /// <summary>A single range the client should enforce.</summary>
    public class ActiveRange
    {
        [JsonPropertyName("startMs")]
        public long StartMs { get; set; }

        [JsonPropertyName("endMs")]
        public long EndMs { get; set; }

        [JsonPropertyName("action")]
        public string Action { get; set; } = "mute";

        [JsonPropertyName("category")]
        public string Category { get; set; } = string.Empty;

        [JsonPropertyName("severity")]
        public int Severity { get; set; }

        [JsonPropertyName("fadeMs")]
        public int FadeMs { get; set; }

        [JsonPropertyName("label")]
        public string? Label { get; set; }
    }
}
