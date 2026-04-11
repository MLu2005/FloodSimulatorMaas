from __future__ import annotations

import json

import pandas as pd

from flood_evac.visualization.godot_launcher import build_godot_viewer_command, ensure_native_scene
from flood_evac.visualization.replay.workflow import run_replay_export_from_scenario


def _make_bundle(tmp_path):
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

    return run_replay_export_from_scenario(
        scenario_path,
        output_root=tmp_path / "outputs",
        project_root=tmp_path,
    ).output_dir


def test_ensure_native_scene_creates_renderer_file(tmp_path):
    bundle_dir = _make_bundle(tmp_path)
    native_scene_path = ensure_native_scene(bundle_dir)

    assert native_scene_path.exists()
    native_scene = json.loads(native_scene_path.read_text(encoding="utf-8"))
    assert native_scene["coordinate_system"] == "native_world_xz"


def test_build_godot_viewer_command_includes_project_and_bundle(tmp_path):
    bundle_dir = _make_bundle(tmp_path)
    command = build_godot_viewer_command(
        bundle_dir,
        headless=True,
        quit_after=1,
        godot_executable="godot",
    )

    assert command[0] == "godot"
    assert "--path" in command
    assert "--headless" in command
    assert "--quit-after" in command
    assert "--bundle" in command
    assert str(bundle_dir.resolve()) == command[-1]
