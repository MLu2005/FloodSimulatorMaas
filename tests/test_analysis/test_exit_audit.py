from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd
import yaml

from flood_evac.analysis.exit_audit import AuditPaths, audit_exits


def test_exit_audit_writes_current_and_candidate_outputs(tmp_path: Path):
    nodes_path = tmp_path / "nodes.parquet"
    edges_path = tmp_path / "edges.parquet"
    scenario_path = tmp_path / "scenario.yaml"
    output_dir = tmp_path / "exit_audit"

    pd.DataFrame([
        {"node_id": 1, "x": 0.0, "y": 0.0, "node_class": "major_intersection", "street_count": 4, "is_major_intersection": True},
        {"node_id": 2, "x": 10.0, "y": 0.0, "node_class": "connector", "street_count": 2, "is_major_intersection": False},
        {"node_id": 3, "x": 100.0, "y": 0.0, "node_class": "major_intersection", "street_count": 4, "is_major_intersection": True},
        {"node_id": 4, "x": 120.0, "y": 0.0, "node_class": "connector", "street_count": 2, "is_major_intersection": False},
    ]).to_parquet(nodes_path)
    pd.DataFrame([
        {
            "edge_id": 10,
            "u": 1,
            "v": 2,
            "key": 0,
            "name": "Local Street",
            "ref": "",
            "highway": "residential",
            "length": 10.0,
            "ff_time_sec": 5.0,
            "speed_kph": 30.0,
            "capacity_veh_per_hour": 600.0,
        },
        {
            "edge_id": 11,
            "u": 1,
            "v": 3,
            "key": 0,
            "name": "Boundary Road",
            "ref": "N1",
            "highway": "primary",
            "length": 100.0,
            "ff_time_sec": 30.0,
            "speed_kph": 80.0,
            "capacity_veh_per_hour": 3000.0,
        },
        {
            "edge_id": 12,
            "u": 3,
            "v": 4,
            "key": 0,
            "name": "Boundary Road",
            "ref": "N1",
            "highway": "primary",
            "length": 20.0,
            "ff_time_sec": 8.0,
            "speed_kph": 80.0,
            "capacity_veh_per_hour": 3000.0,
        },
    ]).to_parquet(edges_path)
    scenario_path.write_text(yaml.safe_dump({
        "version": 1,
        "network": {
            "edges_path": str(edges_path),
            "nodes_path": str(nodes_path),
            "exit_node_ids": [2],
        },
        "demand": {
            "entries": [
                {"origin_node_id": 1, "num_vehicles": 1, "departure_tick": 0},
            ],
        },
        "output": {"write_godot": False},
    }), encoding="utf-8")

    outputs = audit_exits(
        AuditPaths(
            scenario=scenario_path,
            corridors=tmp_path / "missing_corridors.yaml",
            emergency_zones=tmp_path / "missing_emergency.zip",
            flood_extent=tmp_path / "missing_flood.zip",
            study_area=tmp_path / "missing_study.geojson",
            output_dir=output_dir,
            graph_crs="EPSG:32631",
        ),
        boundary_buffer_m=1000.0,
    )

    for output in outputs.values():
        assert Path(output).exists()

    summary = json.loads((output_dir / "exit_audit_summary.json").read_text(encoding="utf-8"))
    assert summary["current_exit_count"] == 1
    assert summary["dominant_current_exit_share"] == 1.0

    current_rows = list(csv.DictReader((output_dir / "current_exits.csv").open(newline="", encoding="utf-8")))
    assert current_rows[0]["node_id"] == "2"
    assert "minor_or_local_road" in current_rows[0]["plausibility_flags"]

    candidate_rows = list(csv.DictReader((output_dir / "candidate_boundary_exits.csv").open(newline="", encoding="utf-8")))
    assert any(row["node_id"] == "3" for row in candidate_rows)
