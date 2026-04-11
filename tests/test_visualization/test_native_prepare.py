from __future__ import annotations

import json

import pandas as pd

from flood_evac.visualization.native.prepare import prepare_native_scene_from_bundle
from flood_evac.visualization.replay.workflow import run_replay_export_from_scenario


def test_prepare_native_scene_from_bundle_writes_centered_world_scene(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    nodes_path = data_dir / "nodes.parquet"
    edges_path = data_dir / "edges.parquet"
    scenario_path = tmp_path / "mini.yaml"

    pd.DataFrame(
        [
            {"node_id": 10, "x": 100.0, "y": 200.0},
            {"node_id": 20, "x": 130.0, "y": 240.0},
        ]
    ).to_parquet(nodes_path, index=False)

    pd.DataFrame(
        [
            {
                "u": 10,
                "v": 20,
                "key": 0,
                "edge_id": 77,
                "length": 50.0,
                "ff_time_sec": 5.0,
                "speed_kph": 36.0,
                "highway": "primary",
                "lanes_est": 1.0,
                "capacity_veh_per_hour": 1800.0,
            }
        ]
    ).to_parquet(edges_path, index=False)

    scenario_path.write_text(
        "\n".join(
            [
                "network:",
                '  edges_path: "data/edges.parquet"',
                '  nodes_path: "data/nodes.parquet"',
                "  exit_node_ids:",
                "    - 20",
                "demand:",
                "  entries:",
                "    - origin_node_id: 10",
                "      num_vehicles: 1",
                "      departure_tick: 0",
                "simulation:",
                "  tick_duration_sec: 5.0",
                "  max_ticks: 10",
                "routing:",
                '  strategy: "static"',
                "seed: 42",
            ]
        ),
        encoding="utf-8",
    )

    export_result = run_replay_export_from_scenario(
        scenario_path,
        output_root=tmp_path / "outputs",
        project_root=tmp_path,
    )

    native_scene_path = prepare_native_scene_from_bundle(export_result.output_dir)
    native_scene = json.loads(native_scene_path.read_text(encoding="utf-8"))

    assert native_scene["scenario_id"] == "mini"
    assert native_scene["coordinate_system"] == "native_world_xz"
    assert native_scene["bounds"]["width"] == 30.0
    assert native_scene["bounds"]["depth"] == 40.0
    assert len(native_scene["nodes"]) == 2
    assert len(native_scene["edges"]) == 1

    first_node = next(node for node in native_scene["nodes"] if node["node_id"] == 10)
    second_node = next(node for node in native_scene["nodes"] if node["node_id"] == 20)
    assert first_node["world_x"] == -15.0
    assert first_node["world_z"] == -20.0
    assert second_node["world_x"] == 15.0
    assert second_node["world_z"] == 20.0
