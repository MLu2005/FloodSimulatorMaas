using System;

namespace FloodEvac.Visualization.UnityViewer.Contracts
{
    [Serializable]
    public sealed class SceneManifestDto
    {
        public string scene_protocol_version = "";
        public string scene_id = "";
        public string generator = "";
        public string generator_version = "";
        public string source_crs = "";
        public float scene_origin_x = 0.0f;
        public float scene_origin_y = 0.0f;
        public string world_up_axis = "Y";
        public float unit_scale_meters = 1.0f;
        public bool has_buildings = false;
        public bool has_terrain = false;
        public bool has_water = false;
        public bool has_vegetation = false;
        public int road_binding_count = 0;
        public int node_binding_count = 0;
        public SceneCapabilitiesDto capabilities = new();
        public SceneArtifactsDto artifacts = new();
    }

    [Serializable]
    public sealed class SceneCapabilitiesDto
    {
        public bool static_city_mesh = false;
        public bool road_bindings = true;
        public bool node_bindings = true;
        public bool terrain_mesh = false;
        public bool building_meshes = false;
        public bool water_mesh = false;
        public bool vegetation_mesh = false;
    }

    [Serializable]
    public sealed class SceneArtifactsDto
    {
        public string scene_manifest = "scene_manifest.json";
        public string static_scene = "static_scene.glb";
        public string road_bindings = "road_bindings.json";
        public string node_bindings = "node_bindings.json";
    }

    [Serializable]
    public sealed class SceneRoadBindingDto
    {
        public int edge_id = 0;
        public string anchor_id = "";
        public string road_class = "";
        public float lane_count_visual = 1.0f;
        public float click_radius_m = 0.0f;
        public ScenePoint3DDto[] centerline = Array.Empty<ScenePoint3DDto>();
    }

    [Serializable]
    public sealed class SceneNodeBindingDto
    {
        public int node_id = 0;
        public string anchor_id = "";
        public ScenePoint3DDto position = new();
        public float intersection_radius_m = 0.0f;
    }

    [Serializable]
    public sealed class ScenePoint3DDto
    {
        public float x = 0.0f;
        public float y = 0.0f;
        public float z = 0.0f;
    }
}
