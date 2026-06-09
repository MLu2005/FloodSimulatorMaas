#!/usr/bin/env python3
"""
Alexander
 Generate and run the RQ3 river-adjacent experiment.

This script is intentionally river-adjacent only. It covers the RQ3 behavioral
factorial design for the river-adjacent stochastic flood model:

* 1 flood model: river_adjacent
* 3 compliance rates: 1.0, 0.7, 0.4
* 2 departure-delay distributions: normal, uniform
* 2 severities: 0.15, 0.25
* N seeds per condition, default 50

Run:

    python run_rq3_river_adjacent.py --run --workers 8
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))


BASE_SCENARIO = Path("scenarios/maastricht_city_population_weighted.yaml")
DEFAULT_RESULTS_DIR = Path("studies/rq3_departure_compliance")
DEFAULT_PLAN_CSV = Path("outputs/rq3_river_adjacent_plan.csv")
DEFAULT_EXPERIMENT_YAML = Path("studies/rq3_departure_compliance/experiment_river_adjacent.yaml")

COMPLIANCE_RATES = (1.0, 0.7, 0.4)
DISTRIBUTIONS = ("normal", "uniform")
DEFAULT_SEVERITIES = (0.15, 0.25)
RIVER_SUSCEPTIBILITY = "data/layers/water.parquet"


@dataclass(frozen=True)
class RQ3RiverCondition:
    experiment_id: str
    variant: str
    distribution: str
    compliance_rate: float
    severity: float
    severity_label: str
    override: dict[str, Any]


def _rate_token(rate: float) -> str:
    return f"{rate:.1f}"


def _severity_label(severity: float) -> str:
    return f"severity{int(round(severity * 100))}"


def _behavior_patch(compliance_rate: float, distribution: str) -> dict[str, Any]:
    return {
        "mode": "heterogeneous",
        "compliance_rate": compliance_rate,
        "departure_delay_distribution": distribution,
        "departure_delay_max_ticks": 1440,
        "information_access": 0.9,
        "rerouting_willingness": 0.75,
    }


def build_conditions(*, severities: tuple[float, ...], num_seeds: int) -> list[RQ3RiverCondition]:
    conditions: list[RQ3RiverCondition] = []
    for severity in severities:
        severity_label = _severity_label(severity)
        for compliance_rate in COMPLIANCE_RATES:
            for distribution in DISTRIBUTIONS:
                rate = _rate_token(compliance_rate)
                variant = f"river_adjacent_{distribution}_compliance{rate}_{severity_label}"
                experiment_id = f"rq3_river_{distribution}_compliance{rate}_{severity_label}"
                override = {
                    "params": {
                        "variant": variant,
                        "flood_model": "river_adjacent",
                        "departure_delay_distribution": distribution,
                        "compliance_rate": compliance_rate,
                        "hazard_severity_level": severity,
                        "intensity": severity_label,
                    },
                    "config_patch": {
                        "behavior": _behavior_patch(compliance_rate, distribution),
                        "hazard": {
                            "events": [],
                            "stochastic": {
                                "severity_level": severity,
                                "susceptibility_source": RIVER_SUSCEPTIBILITY,
                                "flood_type": "river_adjacent",
                                "river_adjacent_distance": 50.0,
                                "num_seeds": num_seeds,
                            },
                        },
                    },
                }
                conditions.append(
                    RQ3RiverCondition(
                        experiment_id=experiment_id,
                        variant=variant,
                        distribution=distribution,
                        compliance_rate=compliance_rate,
                        severity=severity,
                        severity_label=severity_label,
                        override=override,
                    )
                )
    return conditions


def write_plan_csv(conditions: list[RQ3RiverCondition], path: Path, num_seeds: int) -> Path:
    path = PROJECT_ROOT / path if not path.is_absolute() else path
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "experiment_id",
                "variant",
                "flood_model",
                "distribution",
                "compliance_rate",
                "severity",
                "seed_min",
                "seed_max",
                "run_count",
            ],
        )
        writer.writeheader()
        for condition in conditions:
            writer.writerow(
                {
                    "experiment_id": condition.experiment_id,
                    "variant": condition.variant,
                    "flood_model": "river_adjacent",
                    "distribution": condition.distribution,
                    "compliance_rate": condition.compliance_rate,
                    "severity": condition.severity_label,
                    "seed_min": 0,
                    "seed_max": num_seeds - 1,
                    "run_count": num_seeds,
                }
            )
    return path


def write_experiment_yaml(
    conditions: list[RQ3RiverCondition],
    path: Path,
    num_seeds: int,
) -> Path:
    try:
        import yaml
    except ImportError as exc:
        raise SystemExit(
            "PyYAML is required to write experiment YAML. Install the project dependencies first."
        ) from exc

    path = PROJECT_ROOT / path if not path.is_absolute() else path
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "scenario": str(BASE_SCENARIO),
        "num_seeds": num_seeds,
        "experiments": [
            {
                "id": condition.experiment_id,
                "overrides": [condition.override],
            }
            for condition in conditions
        ],
    }
    with path.open("w", encoding="utf-8") as handle:
        yaml.safe_dump(payload, handle, sort_keys=False)
    return path


def run_conditions(
    conditions: list[RQ3RiverCondition],
    *,
    num_seeds: int,
    workers: int,
    results_dir: Path,
    force_rerun: bool,
) -> None:
    from flood_evac.config.loader import ScenarioLoader
    from flood_evac.experiment.runner import ExperimentRunner

    base_config = ScenarioLoader.load(PROJECT_ROOT / BASE_SCENARIO)
    resolved_results_dir = PROJECT_ROOT / results_dir if not results_dir.is_absolute() else results_dir
    runner = ExperimentRunner(
        base_config,
        num_seeds=num_seeds,
        scenario_name=BASE_SCENARIO.stem,
        results_dir=resolved_results_dir,
        force=force_rerun,
        max_workers=workers,
    )

    for index, condition in enumerate(conditions, start=1):
        print(
            f"[{index:02d}/{len(conditions):02d}] {condition.experiment_id} "
            f"({num_seeds} seeds)",
            flush=True,
        )
        result = runner.run_experiment(condition.experiment_id, [condition.override])
        mean_clearance = (
            "n/a"
            if result.mean_clearance_time is None
            else f"{result.mean_clearance_time:.1f}"
        )
        print(
            "    "
            f"runs={result.num_runs} "
            f"mean_clearance={mean_clearance} "
            f"mean_evacuated={result.mean_evacuated:.1f} "
            f"mean_trapped={result.mean_trapped:.1f}",
            flush=True,
        )


def _parse_index_variant(variant: str) -> tuple[str, str, str] | None:
    if variant.startswith("river_adjacent_"):
        rest = variant.removeprefix("river_adjacent_")
    elif variant.startswith(("normal_", "uniform_")):
        rest = variant
    else:
        return None
    try:
        distribution, compliance_part, severity = rest.split("_", maxsplit=2)
    except ValueError:
        return None
    if not compliance_part.startswith("compliance"):
        return None
    compliance = compliance_part.removeprefix("compliance")
    compliance = {"10": "1.0", "7": "0.7", "4": "0.4"}.get(compliance, compliance)
    return distribution, compliance, severity


def postprocess_index(
    *,
    results_dir: Path,
    expected_conditions: list[RQ3RiverCondition],
    num_seeds: int,
) -> None:
    results_dir = PROJECT_ROOT / results_dir if not results_dir.is_absolute() else results_dir
    index_path = results_dir / "index.csv"
    if not index_path.exists():
        print(f"No index.csv found at {index_path}; skipping postprocess.")
        return

    with index_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fieldnames = reader.fieldnames or []

    deduped: OrderedDict[tuple[str, str, str, str], dict[str, str]] = OrderedDict()
    for row in rows:
        key = (row["scenario"], row["experiment_id"], row["variant"], row["seed"])
        deduped.setdefault(key, row)

    dedup_path = results_dir / "index_dedup.csv"
    with dedup_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(deduped.values())

    rows_by_condition: defaultdict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    observed: set[tuple[str, str, str, int]] = set()
    for row in deduped.values():
        parsed = _parse_index_variant(row.get("variant", ""))
        if parsed is None:
            continue
        distribution, compliance, severity = parsed
        condition_key = (distribution, compliance, severity)
        rows_by_condition[condition_key].append(row)
        observed.add((*condition_key, int(row["seed"])))

    coverage_path = results_dir / "coverage_summary.csv"
    with coverage_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "flood_model",
                "distribution",
                "compliance_rate",
                "severity",
                "unique_run_count",
                "seeds_present",
                "missing_seeds",
                "blank_clearance_time_count",
            ],
        )
        writer.writeheader()
        for condition in expected_conditions:
            key = (
                condition.distribution,
                _rate_token(condition.compliance_rate),
                condition.severity_label,
            )
            condition_rows = rows_by_condition.get(key, [])
            seeds = sorted({int(row["seed"]) for row in condition_rows})
            missing = [seed for seed in range(num_seeds) if seed not in seeds]
            writer.writerow(
                {
                    "flood_model": "river_adjacent",
                    "distribution": key[0],
                    "compliance_rate": key[1],
                    "severity": key[2],
                    "unique_run_count": len(seeds),
                    "seeds_present": " ".join(map(str, seeds)),
                    "missing_seeds": " ".join(map(str, missing)),
                    "blank_clearance_time_count": sum(
                        1 for row in condition_rows if row.get("clearance_time", "") == ""
                    ),
                }
            )

    expected = {
        (
            condition.distribution,
            _rate_token(condition.compliance_rate),
            condition.severity_label,
            seed,
        )
        for condition in expected_conditions
        for seed in range(num_seeds)
    }
    missing_path = results_dir / "missing_runs.csv"
    with missing_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["flood_model", "distribution", "compliance_rate", "severity", "seed"],
        )
        writer.writeheader()
        for distribution, compliance, severity, seed in sorted(expected - observed):
            writer.writerow(
                {
                    "flood_model": "river_adjacent",
                    "distribution": distribution,
                    "compliance_rate": compliance,
                    "severity": severity,
                    "seed": seed,
                }
            )

    print(f"Postprocessed index: {dedup_path}")
    print(f"Coverage summary   : {coverage_path}")
    print(f"Missing runs       : {missing_path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build and run the RQ3 river-adjacent experiment.")
    parser.add_argument("--num-seeds", type=int, default=50, help="Seeds per condition")
    parser.add_argument(
        "--severities",
        nargs="+",
        type=float,
        default=list(DEFAULT_SEVERITIES),
        help="River-adjacent severity levels",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=DEFAULT_RESULTS_DIR,
        help="Directory for simulation outputs and index files",
    )
    parser.add_argument(
        "--plan-csv",
        type=Path,
        default=DEFAULT_PLAN_CSV,
        help="Where to write the condition plan CSV",
    )
    parser.add_argument("--write-yaml", action="store_true", help="Also write a CLI-compatible experiment YAML")
    parser.add_argument(
        "--experiment-yaml",
        type=Path,
        default=DEFAULT_EXPERIMENT_YAML,
        help="Path for --write-yaml output",
    )
    parser.add_argument("--run", action="store_true", help="Actually run simulations")
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, min(8, os.cpu_count() or 1)),
        help="Parallel worker count when --run is set",
    )
    parser.add_argument("--force-rerun", action="store_true", help="Ignore cached run folders")
    parser.add_argument(
        "--skip-postprocess",
        action="store_true",
        help="Do not write index_dedup.csv, coverage_summary.csv, or missing_runs.csv",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    if args.num_seeds < 1:
        raise SystemExit("--num-seeds must be at least 1")

    conditions = build_conditions(severities=tuple(args.severities), num_seeds=args.num_seeds)
    total_runs = len(conditions) * args.num_seeds
    plan_path = write_plan_csv(conditions, args.plan_csv, args.num_seeds)

    print("RQ3 river-adjacent experiment")
    print(f"  Conditions : {len(conditions)}")
    print(f"  Seeds each : {args.num_seeds}")
    print(f"  Total runs : {total_runs}")
    print(f"  Plan CSV   : {plan_path}")

    if args.write_yaml:
        yaml_path = write_experiment_yaml(conditions, args.experiment_yaml, args.num_seeds)
        print(f"  YAML       : {yaml_path}")

    if not args.run:
        print("Plan only. Add --run to execute the simulations.")
        return

    run_conditions(
        conditions,
        num_seeds=args.num_seeds,
        workers=args.workers,
        results_dir=args.results_dir,
        force_rerun=args.force_rerun,
    )
    if not args.skip_postprocess:
        postprocess_index(
            results_dir=args.results_dir,
            expected_conditions=conditions,
            num_seeds=args.num_seeds,
        )


if __name__ == "__main__":
    main()
