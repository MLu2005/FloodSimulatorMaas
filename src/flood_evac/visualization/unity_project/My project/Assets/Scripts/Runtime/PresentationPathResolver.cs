using System.IO;
using FloodEvac.Visualization.UnityViewer.Contracts;

namespace FloodEvac.Visualization.UnityViewer.Runtime
{
    public static class PresentationPathResolver
    {
        public static string ResolveSceneManifestPath(PresentationManifestDto manifest)
        {
            return Path.Combine(manifest.scene_bundle_dir, manifest.artifacts.scene_manifest);
        }

        public static string ResolveRoadBindingsPath(PresentationManifestDto manifest)
        {
            return Path.Combine(manifest.scene_bundle_dir, manifest.artifacts.road_bindings);
        }

        public static string ResolveNodeBindingsPath(PresentationManifestDto manifest)
        {
            return Path.Combine(manifest.scene_bundle_dir, manifest.artifacts.node_bindings);
        }

        public static string ResolveReplayManifestPath(PresentationManifestDto manifest)
        {
            return Path.Combine(manifest.replay_bundle_dir, manifest.artifacts.replay_manifest);
        }

        public static string ResolveTimelineEventsPath(PresentationManifestDto manifest, ReplayManifestDto replayManifest)
        {
            return Path.Combine(manifest.replay_bundle_dir, replayManifest.artifacts.timeline_events);
        }
    }
}
