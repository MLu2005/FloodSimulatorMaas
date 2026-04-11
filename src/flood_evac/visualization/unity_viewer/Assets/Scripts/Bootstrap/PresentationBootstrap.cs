using FloodEvac.Visualization.UnityViewer.Contracts;
using FloodEvac.Visualization.UnityViewer.Runtime;
using UnityEngine;

namespace FloodEvac.Visualization.UnityViewer.Bootstrap
{
    public sealed class PresentationBootstrap : MonoBehaviour
    {
        [SerializeField]
        private string presentationManifestPath = "";

        private void Start()
        {
            if (string.IsNullOrWhiteSpace(presentationManifestPath))
            {
                Debug.LogError("Presentation manifest path is empty.");
                return;
            }

            var presentation = JsonFileLoader.LoadObject<PresentationManifestDto>(presentationManifestPath);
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

            Debug.Log(
                $"Loaded presentation={presentation.presentation_id} renderer={presentation.renderer_target} " +
                $"scene={sceneManifest.scene_id} roads={roadBindings.Length} nodes={nodeBindings.Length} " +
                $"scenario={replayManifest.scenario_id} maxTick={replayManifest.max_tick}"
            );
        }
    }
}
