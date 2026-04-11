from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SceneBuildCapabilities:
    static_city_mesh: bool = True
    road_bindings: bool = True
    node_bindings: bool = True
    terrain_mesh: bool = False
    building_meshes: bool = False
    water_mesh: bool = False
    vegetation_mesh: bool = False


@dataclass
class SceneArtifacts:
    scene_manifest: str = "scene_manifest.json"
    static_scene: str = "static_scene.glb"
    road_bindings: str = "road_bindings.json"
    node_bindings: str = "node_bindings.json"


@dataclass
class SceneManifest:
    scene_protocol_version: str
    scene_id: str
    generator: str
    generator_version: str | None = None
    source_crs: str = "projected_xy_meters"
    scene_origin_x: float = 0.0
    scene_origin_y: float = 0.0
    world_up_axis: str = "Y"
    unit_scale_meters: float = 1.0
    has_buildings: bool = False
    has_terrain: bool = False
    has_water: bool = False
    has_vegetation: bool = False
    road_binding_count: int = 0
    node_binding_count: int = 0
    capabilities: SceneBuildCapabilities = field(default_factory=SceneBuildCapabilities)
    artifacts: SceneArtifacts = field(default_factory=SceneArtifacts)


@dataclass
class ScenePoint3D:
    x: float
    y: float
    z: float


@dataclass
class SceneRoadBindingRecord:
    edge_id: int
    anchor_id: str
    road_class: str | None = None
    lane_count_visual: float | None = None
    click_radius_m: float = 0.0
    centerline: list[ScenePoint3D] = field(default_factory=list)


@dataclass
class SceneNodeBindingRecord:
    node_id: int
    anchor_id: str
    position: ScenePoint3D
    intersection_radius_m: float = 0.0
