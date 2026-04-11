using System;

namespace FloodEvac.Visualization.UnityViewer.Contracts
{
    [Serializable]
    public sealed class PresentationManifestDto
    {
        public string presentation_protocol_version = "";
        public string presentation_id = "";
        public string renderer_target = "";
        public string scene_bundle_dir = "";
        public string replay_bundle_dir = "";
        public float unit_scale_meters = 1.0f;
        public PresentationCapabilitiesDto capabilities = new();
        public PresentationArtifactsDto artifacts = new();
    }

    [Serializable]
    public sealed class PresentationCapabilitiesDto
    {
        public bool static_scene = true;
        public bool replay_bundle = true;
        public bool road_overlays = true;
        public bool vehicle_instances = false;
        public bool cinematic_cameras = false;
        public bool live_stream_supported = false;
    }

    [Serializable]
    public sealed class PresentationArtifactsDto
    {
        public string replay_manifest = "manifest.json";
        public string scene_manifest = "scene_manifest.json";
        public string static_scene = "static_scene.glb";
        public string road_bindings = "road_bindings.json";
        public string node_bindings = "node_bindings.json";
    }
}
