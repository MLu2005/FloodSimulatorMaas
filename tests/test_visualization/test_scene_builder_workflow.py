from __future__ import annotations

import json
from pathlib import Path

from flood_evac.visualization.scene_builder import initialize_scene_bundle_from_replay


def test_initialize_scene_bundle_from_replay_creates_bindings_from_replay_bundle(tmp_path) -> None:
    bundle_dir = tmp_path / "run_demo"
    bundle_dir.mkdir()

    _write_json(
        bundle_dir / "manifest.json",
        {
            "scenario_id": "demo",
            "coordinate_system": "projected_xy_meters",
            "artifacts": {
                "network_nodes": "network_nodes.json",
                "network_edges": "network_edges.json",
            },
            "capabilities": {},
        },
    )
    _write_json(
        bundle_dir / "network_nodes.json",
        [
            {"node_id": 1, "x": 100.0, "y": 200.0},
            {"node_id": 2, "x": 140.0, "y": 230.0},
            {"node_id": 3, "x": 180.0, "y": 260.0},
        ],
    )
    _write_json(
        bundle_dir / "network_edges.json",
        [
            {"edge_id": 10, "u": 1, "v": 2, "key": 0, "lanes_est": 1.0, "highway": "residential"},
            {"edge_id": 11, "u": 2, "v": 3, "key": 0, "lanes_est": 2.0, "highway": "primary"},
        ],
    )

    result = initialize_scene_bundle_from_replay(bundle_dir, output_root=tmp_path / "scenes")

    assert result.scene_id == "demo_scene"
    assert result.output_dir == tmp_path / "scenes" / "demo_scene"

    manifest = _read_json(result.output_dir / "scene_manifest.json")
    road_bindings = _read_json(result.output_dir / "road_bindings.json")
    node_bindings = _read_json(result.output_dir / "node_bindings.json")

    assert manifest["generator"] == "osm2world"
    assert manifest["capabilities"]["static_city_mesh"] is False
    assert manifest["road_binding_count"] == 2
    assert manifest["node_binding_count"] == 3
    assert road_bindings[0]["anchor_id"] == "edge_10"
    assert road_bindings[1]["click_radius_m"] == 7.2
    assert len(road_bindings[0]["centerline"]) == 2
    assert node_bindings[1]["anchor_id"] == "node_2"
    assert node_bindings[1]["intersection_radius_m"] >= 4.0


def test_initialize_scene_bundle_from_replay_prefers_native_scene_geometry(tmp_path) -> None:
    bundle_dir = tmp_path / "run_demo"
    bundle_dir.mkdir()

    _write_json(
        bundle_dir / "manifest.json",
        {
            "scenario_id": "demo",
            "coordinate_system": "projected_xy_meters",
            "artifacts": {
                "network_nodes": "network_nodes.json",
                "network_edges": "network_edges.json",
            },
            "capabilities": {},
        },
    )
    _write_json(bundle_dir / "network_nodes.json", [])
    _write_json(bundle_dir / "network_edges.json", [])
    _write_json(
        bundle_dir / "native_scene.json",
        {
            "nodes": [
                {"node_id": 1, "world_x": 1000.0, "world_y": 0.0, "world_z": 500.0},
                {"node_id": 2, "world_x": 1040.0, "world_y": 0.0, "world_z": 520.0},
            ],
            "edges": [
                {
                    "edge_id": 99,
                    "u": 1,
                    "v": 2,
                    "key": 0,
                    "lanes_est": 3.0,
                    "highway": "trunk",
                    "start_x": 1000.0,
                    "start_y": 0.0,
                    "start_z": 500.0,
                    "end_x": 1040.0,
                    "end_y": 0.0,
                    "end_z": 520.0,
                }
            ],
        },
    )

    result = initialize_scene_bundle_from_replay(
        bundle_dir,
        output_root=tmp_path / "scenes",
        scene_id="custom_scene",
        generator="osm2world-test",
    )

    manifest = _read_json(result.output_dir / "scene_manifest.json")
    road_bindings = _read_json(result.output_dir / "road_bindings.json")
    node_bindings = _read_json(result.output_dir / "node_bindings.json")

    assert result.scene_id == "custom_scene"
    assert manifest["generator"] == "osm2world-test"
    assert road_bindings[0]["road_class"] == "trunk"
    assert road_bindings[0]["lane_count_visual"] == 3.0
    assert road_bindings[0]["centerline"][0]["x"] == -20.0
    assert road_bindings[0]["centerline"][1]["z"] == 10.0
    assert node_bindings[0]["position"]["z"] == -10.0


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))
