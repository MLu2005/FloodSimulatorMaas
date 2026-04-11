from __future__ import annotations

import json

import pandas as pd

from flood_evac.visualization.replay.workflow import run_replay_export_from_scenario


def test_run_replay_export_from_scenario_writes_real_bundle(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    nodes_path = data_dir / "nodes.parquet"
    edges_path = data_dir / "edges.parquet"
    scenario_path = tmp_path / "mini.yaml"

    pd.DataFrame(
        [
            {"node_id": 0, "x": 0.0, "y": 0.0},
            {"node_id": 1, "x": 10.0, "y": 0.0},
            {"node_id": 2, "x": 20.0, "y": 0.0},
        ]
    ).to_parquet(nodes_path, index=False)

    pd.DataFrame(
        [
            {
                "u": 0,
                "v": 1,
                "key": 0,
                "edge_id": 1,
                "length": 100.0,
                "ff_time_sec": 10.0,
                "speed_kph": 36.0,
                "highway": "primary",
                "lanes_est": 1.0,
                "capacity_veh_per_hour": 1800.0,
            },
            {
                "u": 1,
                "v": 2,
                "key": 0,
                "edge_id": 2,
                "length": 100.0,
                "ff_time_sec": 10.0,
                "speed_kph": 36.0,
                "highway": "primary",
                "lanes_est": 1.0,
                "capacity_veh_per_hour": 1800.0,
            },
        ]
    ).to_parquet(edges_path, index=False)

    scenario_path.write_text(
        "\n".join(
            [
                "network:",
                '  edges_path: "data/edges.parquet"',
                '  nodes_path: "data/nodes.parquet"',
                "  exit_node_ids:",
                "    - 2",
                "demand:",
                "  entries:",
                "    - origin_node_id: 0",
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

    assert export_result.scenario_id == "mini"
    assert export_result.output_dir.exists()
    assert export_result.simulation_result.total_evacuated == 1
    assert export_result.simulation_result.total_trapped == 0

    manifest = json.loads(
        export_result.artifact_paths["manifest"].read_text(encoding="utf-8")
    )
    assert manifest["scenario_id"] == "mini"
    assert manifest["capabilities"]["edge_state_frames"] is True
    assert manifest["capabilities"]["packet_state_frames"] is True
    assert manifest["edge_state_encoding"] == "sparse_tick_records"
    assert manifest["packet_state_encoding"] == "full_tick_records"
    assert manifest["node_count"] == 3
    assert manifest["edge_count"] == 2

    tick_metrics = json.loads(
        export_result.artifact_paths["tick_metrics"].read_text(encoding="utf-8")
    )
    packet_frames = json.loads(
        export_result.artifact_paths["packet_state_frames"].read_text(encoding="utf-8")
    )
    edge_frames = json.loads(
        export_result.artifact_paths["edge_state_frames"].read_text(encoding="utf-8")
    )

    assert len(tick_metrics) >= 1
    assert len(packet_frames) >= 1
    assert len(edge_frames) >= 2
