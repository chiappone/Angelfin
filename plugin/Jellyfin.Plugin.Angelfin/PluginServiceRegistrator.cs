using MediaBrowser.Controller;
using MediaBrowser.Controller.MediaSegments;
using MediaBrowser.Controller.Plugins;
using Microsoft.Extensions.DependencyInjection;

namespace Jellyfin.Plugin.Angelfin;

/// <summary>
/// Registers Angelfin services into the Jellyfin host DI container.
/// </summary>
public class PluginServiceRegistrator : IPluginServiceRegistrator
{
    public void RegisterServices(IServiceCollection serviceCollection, IServerApplicationHost applicationHost)
    {
        serviceCollection.AddSingleton<FilterStore>();
        serviceCollection.AddSingleton<IMediaSegmentProvider, AngelfinSegmentProvider>();
    }
}
