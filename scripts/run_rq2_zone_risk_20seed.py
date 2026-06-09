# Main contributor: George
"""Run the 20-seed RQ2 zone-risk experiment and rebuild its artifacts."""
from __future__ import annotations

import argparse
from pathlib import Path

from flood_evac.analysis.zone_risk import build_zone_risk_artifacts
from flood_evac.config.loader import ScenarioLoader
from flood_evac.experiment.runner import ExperimentRunner


EXPERIMENT_ID = "rq2_zone_risk_adaptive_s25_20seed"
VARIANT = "rq2_zone_risk_adaptive_s25"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="scenarios/maastricht_city_population_weighted.yaml")
    parser.add_argument("--results-dir", default="results/rq2_zone_risk_20seed")
    parser.add_argument("--out", default="report/figures/rq2_zone_risk_20seed")
    parser.add_argument("--num-seeds", type=int, default=20)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    base = ScenarioLoader.load(Path(args.scenario))
    runner = ExperimentRunner(
        base,
        num_seeds=args.num_seeds,
        scenario_name=Path(args.scenario).stem,
        results_dir=Path(args.results_dir),
        force=args.force,
        max_workers=args.workers,
    )
    result = runner.run_experiment(EXPERIMENT_ID, [_override()])
    print(
        "Completed "
        f"{result.num_runs} runs: mean_evacuated={result.mean_evacuated:.1f}, "
        f"mean_trapped={result.mean_trapped:.1f}, "
        f"mean_clearance_time={result.mean_clearance_time}"
    )

    out = build_zone_risk_artifacts(
        args.results_dir,
        args.out,
        experiment_id=EXPERIMENT_ID,
    )
    print(f"RQ2 artifacts written to {out}")


def _override() -> dict:
    return {
        "params": {
            "rq": "zone_risk",
            "variant": VARIANT,
            "routing": "adaptive",
            "hazard": "stochastic_s25",
            "hazard_severity": 0.25,
            "max_events": 160,
            "profile": "realistic_local",
        },
        "config_patch": {
            "routing": {
                "strategy": "adaptive",
                "reroute_interval": 10,
                "k_paths": 5,
                "congestion_weight": 0.5,
            },
            "hazard": {
                "events": [],
                "stochastic": {
                    "severity_level": 0.25,
                    "susceptibility_source": (
                        "data/dtm/terrain_merged/output/edges_with_terrain_merged.parquet"
                    ),
                    "num_seeds": 20,
                    "max_events": 160,
                },
            },
            "behavior": {
                "mode": "heterogeneous",
                "compliance_rate": 0.76,
                "departure_delay_distribution": "uniform",
                "departure_delay_max_ticks": 1440,
                "information_access": 0.85,
                "information_lag_ticks": 0,
                "rerouting_willingness": 0.75,
                "vehicle_type_distribution": {
                    "car": 0.95,
                    "truck": 0.02,
                    "bus": 0.02,
                    "emergency": 0.01,
                },
                "risk_tolerance_baseline": 0.35,
                "max_flood_depth_crossable_baseline": 0.3,
                "evacuation_order_adherence_baseline": 0.76,
                "local_knowledge_baseline": 0.45,
                "known_exit_count_baseline": 3,
                "lookahead_edges_baseline": 5,
                "route_discovery_mode": "delayed_global",
                "route_discovery_delay_ticks_baseline": 6,
                "panic_level_baseline": 0.25,
                "household_size_distribution": {
                    "1": 0.36,
                    "2": 0.34,
                    "3": 0.13,
                    "4": 0.1,
                    "5": 0.05,
                    "6": 0.02,
                },
                "panic_modifier_solo": -0.05,
                "panic_modifier_family_with_children": 0.2,
                "panic_modifier_elderly_couple": 0.1,
                "family_with_children_threshold": 3,
                "elderly_couple_threshold": 2,
            },
        },
    }


if __name__ == "__main__":
    main()
