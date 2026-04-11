from __future__ import annotations

from dataclasses import asdict

from flood_evac.visualization.presentation import PresentationManifest
from flood_evac.visualization.scene_builder import (
    SceneManifest,
    SceneNodeBindingRecord,
    ScenePoint3D,
    SceneRoadBindingRecord,
)


def test_scene_manifest_and_bindings_serialize_cleanly() -> None:
    manifest = SceneManifest(
        scene_protocol_version="0.1.0",
        scene_id="district_a",
        generator="osm2world",
        generator_version="0.5.0",
        has_buildings=True,
        road_binding_count=1,
        node_binding_count=1,
    )
    road_binding = SceneRoadBindingRecord(
        edge_id=42,
        anchor_id="road_42",
        road_class="residential",
        lane_count_visual=2.0,
        click_radius_m=7.5,
        centerline=[
            ScenePoint3D(x=0.0, y=0.0, z=0.0),
            ScenePoint3D(x=12.5, y=0.0, z=4.0),
        ],
    )
    node_binding = SceneNodeBindingRecord(
        node_id=7,
        anchor_id="node_7",
        position=ScenePoint3D(x=12.5, y=0.0, z=4.0),
        intersection_radius_m=5.0,
    )

    manifest_dict = asdict(manifest)
    road_dict = asdict(road_binding)
    node_dict = asdict(node_binding)

    assert manifest_dict["artifacts"]["static_scene"] == "static_scene.glb"
    assert manifest_dict["capabilities"]["road_bindings"] is True
    assert road_dict["centerline"][1]["z"] == 4.0
    assert node_dict["position"]["x"] == 12.5


def test_presentation_manifest_defaults_to_unity_scene_and_replay_bundle() -> None:
    manifest = PresentationManifest(
        presentation_protocol_version="0.1.0",
        presentation_id="demo_presentation",
        scene_bundle_dir="outputs/scenes/demo_scene",
        replay_bundle_dir="outputs/replay/run_demo",
    )

    manifest_dict = asdict(manifest)

    assert manifest_dict["renderer_target"] == "unity"
    assert manifest_dict["capabilities"]["static_scene"] is True
    assert manifest_dict["artifacts"]["road_bindings"] == "road_bindings.json"
