from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fieldnames)
    w.writeheader()
    for r in rows:
        w.writerow(r)
    path.write_text(buf.getvalue(), encoding="utf-8", newline="")


def write_fake_run(
    results_dir: Path,
    *,
    scenario: str,
    seed: int,
    config_hash: str,
    clearance_time: int | None,
    total_evacuated: int,
    total_trapped: int,
    mean_travel_time: float,
    routing_strategy: str = "adaptive",
    compliance_rate: float = 1.0,
    information_access: float = 1.0,
    local_knowledge_baseline: float = 0.3,
    departure_delay_distribution: str = "none",
    num_ticks: int | None = None,
    agents: list[dict] | None = None,
    snapshots: list[dict] | None = None,
) -> Path:
    """Create one results/<run>/ folder with summary, snapshots, agents, meta.

    clearance_time None -> censored run (empty cell, reads back as NaN).
    """
    run_dir = results_dir / f"{scenario}__seed{seed}__{config_hash}"
    run_dir.mkdir(parents=True, exist_ok=True)

    clearance_cell = "" if clearance_time is None else clearance_time
    if num_ticks is None:
        num_ticks = 9999 if clearance_time is None else clearance_time + 1

    _write_csv(
        run_dir / "summary.csv",
        ["scenario", "seed", "config_hash", "schema_version", "clearance_time",
         "total_evacuated", "total_trapped", "mean_travel_time",
         "top_bottleneck_edges", "num_ticks", "wallclock_sec"],
        [{"scenario": scenario, "seed": seed, "config_hash": config_hash,
          "schema_version": 3, "clearance_time": clearance_cell,
          "total_evacuated": total_evacuated, "total_trapped": total_trapped,
          "mean_travel_time": mean_travel_time, "top_bottleneck_edges": "1;2;3",
          "num_ticks": num_ticks, "wallclock_sec": 1.0}],
    )

    snapshots = snapshots or [
        {"tick": 0, "waiting": 10, "at_node": 0, "in_transit": 0,
         "in_queue": 0, "evacuated": 0, "trapped": 0},
        {"tick": 1, "waiting": 0, "at_node": 0, "in_transit": 2,
         "in_queue": 8, "evacuated": 0, "trapped": 0},
    ]
    _write_csv(
        run_dir / "snapshots.csv",
        ["tick", "waiting", "at_node", "in_transit", "in_queue", "evacuated", "trapped"],
        snapshots,
    )

    agents = agents or [
        {"agent_id": 1, "origin_node": 1001, "departure_tick": 0, "arrival_tick": clearance_time,
         "status": "EVACUATED", "route_length_m": 1000.0, "travel_time_sec": mean_travel_time,
         "exposure_ticks": 0, "num_vehicles": 1, "departure_delay": 0,
         "effective_departure_tick": 0, "compliance_rate": compliance_rate,
         "information_access": information_access, "rerouting_willingness": 1.0,
         "vehicle_type": "car", "risk_tolerance": 0.5, "max_flood_depth_crossable": 0.3,
         "evacuation_order_adherence": 1.0, "local_knowledge": local_knowledge_baseline,
         "panic_level": 0.2, "household_size": 1},
        {"agent_id": 2, "origin_node": 1002, "departure_tick": 0, "arrival_tick": "",
         "status": "TRAPPED", "route_length_m": 500.0, "travel_time_sec": "",
         "exposure_ticks": 3, "num_vehicles": 1, "departure_delay": 0,
         "effective_departure_tick": 0, "compliance_rate": compliance_rate,
         "information_access": information_access, "rerouting_willingness": 1.0,
         "vehicle_type": "car", "risk_tolerance": 0.5, "max_flood_depth_crossable": 0.3,
         "evacuation_order_adherence": 1.0, "local_knowledge": local_knowledge_baseline,
         "panic_level": 0.2, "household_size": 1},
    ]
    _write_csv(
        run_dir / "agents.csv",
        ["agent_id", "origin_node", "departure_tick", "arrival_tick", "status",
         "route_length_m", "travel_time_sec", "exposure_ticks", "num_vehicles",
         "departure_delay", "effective_departure_tick", "compliance_rate",
         "information_access", "rerouting_willingness", "vehicle_type", "risk_tolerance",
         "max_flood_depth_crossable", "evacuation_order_adherence", "local_knowledge",
         "panic_level", "household_size"],
        agents,
    )

    meta = {
        "config": {
            "routing": {"strategy": routing_strategy},
            "behavior": {
                "compliance_rate": compliance_rate,
                "information_access": information_access,
                "local_knowledge_baseline": local_knowledge_baseline,
                "departure_delay_distribution": departure_delay_distribution,
            },
            "hazard": {"stochastic": {"severity_level": 0.2}},
        },
        "seed": seed,
        "scenario_name": scenario,
        "config_hash": config_hash,
        "schema_version": 3,
        "agent_exposure": {"2": 3},
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return run_dir


@pytest.fixture
def make_run():
    """Factory: write one fake run under any directory."""
    return write_fake_run


@pytest.fixture
def make_index():
    """Factory: write an index.csv next to the run folders."""
    def _write(results_dir: Path, rows: list[dict]) -> Path:
        results_dir = Path(results_dir)
        results_dir.mkdir(parents=True, exist_ok=True)
        fields = ["scenario", "experiment_id", "variant", "params_json",
                  "seed", "config_hash", "clearance_time",
                  "total_evacuated", "total_trapped"]
        path = results_dir / "index.csv"
        _write_csv(path, fields, rows)
        return path
    return _write


@pytest.fixture
def results_dir(tmp_path: Path) -> Path:
    """A results/ dir with two scenarios x two seeds of fake runs."""
    base = tmp_path / "results"
    for seed in (0, 1):
        write_fake_run(
            base, scenario="rq1_static", seed=seed, config_hash=f"aa{seed}0",
            clearance_time=200 + seed * 10, total_evacuated=8, total_trapped=2,
            mean_travel_time=600.0 + seed * 5, routing_strategy="static",
        )
        write_fake_run(
            base, scenario="rq1_adaptive", seed=seed, config_hash=f"bb{seed}0",
            clearance_time=150 + seed * 10, total_evacuated=9, total_trapped=1,
            mean_travel_time=520.0 + seed * 5, routing_strategy="adaptive",
        )
    return base
