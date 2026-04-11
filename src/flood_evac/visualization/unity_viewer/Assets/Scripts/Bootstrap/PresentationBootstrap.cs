using System.IO;
using FloodEvac.Visualization.UnityViewer.Contracts;
using FloodEvac.Visualization.UnityViewer.Runtime;
using UnityEngine;

namespace FloodEvac.Visualization.UnityViewer.Bootstrap
{
    public sealed class PresentationBootstrap : MonoBehaviour
    {
        [SerializeField]
        private string presentationManifestPath = "";

        [SerializeField]
        private string presentationManifestFileName = "presentation_manifest_path.txt";

        [SerializeField]
        private bool buildDebugPreview = true;

        private void Start()
        {
            var resolvedManifestPath = ResolvePresentationManifestPath();
            if (string.IsNullOrWhiteSpace(resolvedManifestPath))
            {
                Debug.LogError("Presentation manifest path is empty and no StreamingAssets path file was found.");
                return;
            }

            var presentation = JsonFileLoader.LoadObject<PresentationManifestDto>(resolvedManifestPath);
            var sceneManifest = JsonFileLoader.LoadObject<SceneManifestDto>(
                PresentationPathResolver.ResolveSceneManifestPath(presentation)
            );
            var replayManifest = JsonFileLoader.LoadObject<ReplayManifestDto>(
                PresentationPathResolver.ResolveReplayManifestPath(presentation)
            );
            var roadBindings = JsonFileLoader.LoadArray<SceneRoadBindingDto>(
                PresentationPathResolver.ResolveRoadBindingsPath(presentation)
            );
            var nodeBindings = JsonFileLoader.LoadArray<SceneNodeBindingDto>(
                PresentationPathResolver.ResolveNodeBindingsPath(presentation)
            );
            var timelineEvents = JsonFileLoader.LoadArray<TimelineEventDto>(
                PresentationPathResolver.ResolveTimelineEventsPath(presentation, replayManifest)
            );

            if (buildDebugPreview)
            {
                var preview = GetComponent<PresentationDebugPreview>();
                if (preview == null)
                {
                    preview = gameObject.AddComponent<PresentationDebugPreview>();
                }

                preview.Build(roadBindings, nodeBindings, timelineEvents);
            }

            Debug.Log(
                $"Loaded presentation={presentation.presentation_id} renderer={presentation.renderer_target} " +
                $"scene={sceneManifest.scene_id} roads={roadBindings.Length} nodes={nodeBindings.Length} " +
                $"events={timelineEvents.Length} scenario={replayManifest.scenario_id} maxTick={replayManifest.max_tick} " +
                $"manifest={resolvedManifestPath}"
            );
        }

        private string ResolvePresentationManifestPath()
        {
            if (!string.IsNullOrWhiteSpace(presentationManifestPath))
            {
                return presentationManifestPath.Trim();
            }

            var manifestPathFile = Path.Combine(Application.streamingAssetsPath, presentationManifestFileName);
            if (!File.Exists(manifestPathFile))
            {
                return string.Empty;
            }

            return File.ReadAllText(manifestPathFile).Trim();
        }
    }
}
