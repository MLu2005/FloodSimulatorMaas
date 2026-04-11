from __future__ import annotations

import pandas as pd

from flood_evac.visualization.replay.bundle import ReplayBundle
from flood_evac.visualization.replay.workflow import run_replay_export_from_scenario


def test_replay_bundle_loads_artifacts_and_indexes_frames(tmp_path):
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

    bundle = ReplayBundle.load(export_result.output_dir)

    assert bundle.scenario_id == "mini"
    assert bundle.artifact_path("network_edges").exists()
    assert len(bundle.load_network_nodes()) == 3
    assert len(bundle.load_network_edges()) == 2
    assert len(bundle.load_tick_metrics()) >= 1

    packet_index = bundle.index_frames_by_tick("packet_state_frames")
    assert 0 in packet_index
    assert packet_index[0][0]["agent_id"] == 0
