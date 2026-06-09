using System;
using System.Collections.Generic;
using System.Globalization;
using MediaBrowser.Common.Configuration;
using MediaBrowser.Common.Plugins;
using MediaBrowser.Model.Plugins;
using MediaBrowser.Model.Serialization;
using Jellyfin.Plugin.Angelfin.Configuration;

namespace Jellyfin.Plugin.Angelfin;

/// <summary>
/// Angelfin: VidAngel-style content filtering for Jellyfin.
/// Applies time-coded mute/skip filters to media the user already owns.
/// Distributes filter metadata only - never video.
/// </summary>
public class Plugin : BasePlugin<PluginConfiguration>, IHasWebPages
{
    public Plugin(IApplicationPaths applicationPaths, IXmlSerializer xmlSerializer)
        : base(applicationPaths, xmlSerializer)
    {
        Instance = this;
    }

    public static Plugin? Instance { get; private set; }

    public override string Name => "Angelfin";

    public override Guid Id => Guid.Parse("a1f3e7c2-9b4d-4c8a-bf21-0d6e5a7c1234");

    public override string Description =>
        "Content filtering for Jellyfin. Mutes language and skips scenes using community filter sets.";

    public IEnumerable<PluginPageInfo> GetPages()
    {
        yield return new PluginPageInfo
        {
            Name = Name,
            EmbeddedResourcePath = string.Format(
                CultureInfo.InvariantCulture,
                "{0}.Configuration.configPage.html",
                GetType().Namespace)
        };
    }
}
