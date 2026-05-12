"""
Grid Sweep Runner for Flood Evacuation Simulations

Generates all combinations of demand × hazard × routing × behavior scenarios
and runs each with multiple stochastic seeds.

Usage:
    python -m flood_evac.experiment.grid_sweep --num-seeds 20
    python -m flood_evac.experiment.grid_sweep --seeds 10 --output results/grid_summary.csv
"""
from __future__ import annotations

import argparse
import csv
import itertools
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

import yaml


@dataclass
class ScenarioCombination:
    """One unique scenario configuration from the grid sweep."""

    name: str  # Human-readable identifier
    config: dict[str, Any]  # Merged YAML configuration


@dataclass
class GridSweepResult:
    """Result from one simulation run in the grid sweep."""

    combination_name: str
    seed: int
    status: str
    clearance_time: int | None = None
    total_evacuated: int | None = None
    total_trapped: int | None = None
    mean_travel_time: float | None = None
    num_ticks: int | None = None
    wallclock_sec: float | None = None
    error: str = ""


_GRID_SUMMARY_COLUMNS = [
    "combination_name",
    "seed",
    "status",
    "clearance_time",
    "total_evacuated",
    "total_trapped",
    "mean_travel_time",
    "num_ticks",
    "wallclock_sec",
    "error",
]


def load_yaml(path: Path) -> dict[str, Any]:
    """Load and return parsed YAML file."""
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def merge_scenario_configs(
    base: dict[str, Any],
    *overrides: tuple[Path, str]  # (path, key_to_replace)
) -> dict[str, Any]:
    """
    Merge multiple scenario configs into one.

    Args:
        base: Base configuration (typically demand)
        overrides: Tuples of (path, top_level_key) to merge from other files

    Returns:
        Merged configuration dict
    """
    result = base.copy()

    for path, key in overrides:
        other = load_yaml(path)
        if key in other:
            result[key] = other[key]

    return result


def extract_variations(folder: Path) -> list[tuple[str, Path]]:
    """Extract all variation configs from a folder."""
    variations = []
    if not folder.exists():
        return variations
    for yaml_file in sorted(folder.glob("*.yaml")):
        # Extract variation name from filename (e.g., "demand_baseline" -> "baseline")
        name = yaml_file.stem
        # Remove prefix if present (e.g., "demand_baseline" -> "baseline")
        for prefix in ["demand_", "hazard_s", "routing_", "behavior_"]:
            if name.startswith(prefix):
                name = name[len(prefix) :]
        variations.append((name, yaml_file))
    return variations


def generate_grid_sweep(
    scenarios_dir: Path = Path("scenarios"),
) -> list[ScenarioCombination]:
    """
    Generate all combinations of demand × hazard × routing × behavior scenarios.

    Returns:
        List of ScenarioCombination objects representing all unique configs
    """
    demand_folder = scenarios_dir / "04_demand"
    hazard_folder = scenarios_dir / "01_hazard_severity"
    routing_folder = scenarios_dir / "02_routing"
    behavior_folder = scenarios_dir / "03_behavior"

    demands = extract_variations(demand_folder)
    hazards = extract_variations(hazard_folder)
    routings = extract_variations(routing_folder)
    behaviors = extract_variations(behavior_folder)

    print(f"Found variations:")
    print(f"  Demand: {len(demands)} ({[d[0] for d in demands]})")
    print(f"  Hazard: {len(hazards)} ({[h[0] for h in hazards]})")
    print(f"  Routing: {len(routings)} ({[r[0] for r in routings]})")
    print(f"  Behavior: {len(behaviors)} ({[b[0] for b in behaviors]})")

    combinations = []

    # Cross-product of all variations
    for (d_name, d_path), (h_name, h_path), (r_name, r_path), (b_name, b_path) in itertools.product(
        demands, hazards, routings, behaviors
    ):
        combo_name = f"demand_{d_name}__hazard_{h_name}__routing_{r_name}__behavior_{b_name}"

        # Start with demand config as base
        merged = load_yaml(d_path)

        # Merge hazard settings under 'hazard' key
        if h_name != "no_hazard":  # Skip base scenarios that are just no-hazard baselines
            hazard_config = load_yaml(h_path)
            if "hazard" in hazard_config:
                merged["hazard"] = hazard_config["hazard"]

        # Merge routing settings
        if r_name != "static":  # Use demand's built-in or default to static
            routing_config = load_yaml(r_path)
            if "routing" in routing_config:
                merged["routing"] = routing_config["routing"]

        # Merge behavior settings
        if b_name != "full_compliance":  # Use demand's built-in or default to full compliance
            behavior_config = load_yaml(b_path)
            if "behavior" in behavior_config:
                merged["behavior"] = behavior_config["behavior"]

        combinations.append(ScenarioCombination(name=combo_name, config=merged))

    print(f"Generated {len(combinations)} unique combinations")
    return combinations


def write_temp_scenario(config: dict[str, Any], temp_dir: Path) -> Path:
    """Write a merged config to a temporary YAML file and return its path."""
    temp_dir.mkdir(parents=True, exist_ok=True)
    # Use hash of config to create unique filename
    import hashlib

    config_str = str(sorted(config.items()))
    hash_suffix = hashlib.md5(config_str.encode()).hexdigest()[:8]
    temp_path = temp_dir / f"temp_{hash_suffix}.yaml"
    with open(temp_path, "w", encoding="utf-8") as f:
        yaml.dump(config, f)
    return temp_path


def run_single(
    combo: ScenarioCombination,
    seed: int,
    results_dir: Path,
) -> GridSweepResult:
    """Run a single simulation for one combination and seed."""
    t0 = perf_counter()
    temp_dir = results_dir / "temp_scenarios"
    combo_result: GridSweepResult

    try:
        # Write temporary scenario file
        temp_path = write_temp_scenario(combo.config, temp_dir)

        # Use the existing parallel_runner's run logic
        from flood_evac.experiment.parallel_runner import run_or_load

        temp_path_str = str(temp_path)
        config_name = Path(temp_path_str).stem
        result = run_or_load(
            config=combo.config,
            seed=seed,
            results_dir=results_dir,
            scenario_name=f"{combo.name}_s{seed}",
            force=True,  # Force re-run for grid sweep
        )

        combo_result = GridSweepResult(
            combination_name=combo.name,
            seed=seed,
            status="ok",
            clearance_time=result.clearance_time,
            total_evacuated=result.total_evacuated,
            total_trapped=result.total_trapped,
            mean_travel_time=result.mean_travel_time,
            num_ticks=len(result.snapshots),
            wallclock_sec=perf_counter() - t0,
        )
    except Exception as exc:
        combo_result = GridSweepResult(
            combination_name=combo.name,
            seed=seed,
            status="failed",
            wallclock_sec=perf_counter() - t0,
            error=f"{type(exc).__name__}: {exc}",
        )

    return combo_result


def run_grid_sweep(
    *,
    num_seeds: int = 20,
    max_workers: int | None = None,
    results_dir: Path = Path("results"),
    output_path: Path | str | None = None,
) -> list[GridSweepResult]:
    """
    Run the full grid sweep across all scenario combinations.

    Args:
        num_seeds: Number of stochastic seeds per combination
        max_workers: Parallel worker count (default: CPU count)
        results_dir: Directory for run outputs
        output_path: Optional path for summary CSV

    Returns:
        List of all GridSweepResult objects
    """
    combinations = generate_grid_sweep()
    total_runs = len(combinations) * num_seeds

    print(f"\nTotal runs: {len(combinations)} combinations × {num_seeds} seeds = {total_runs}")

    # Build all jobs
    jobs: list[tuple[ScenarioCombination, int]] = [
        (combo, seed) for combo in combinations for seed in range(num_seeds)
    ]

    worker_count = max_workers or min(len(jobs), os.cpu_count() or 1)
    print(f"Using {worker_count} parallel workers")

    results_dir = Path(results_dir)
    output_path = Path(output_path) if output_path else results_dir / "grid_sweep_summary.csv"

    all_results: list[GridSweepResult] = []

    if worker_count == 1:
        # Serial execution
        for i, (combo, seed) in enumerate(jobs):
            if (i + 1) % 10 == 0 or i + 1 == len(jobs):
                print(f"Progress: {i + 1}/{len(jobs)}", flush=True)
            result = run_single(combo, seed, results_dir / "grid_sweep")
            all_results.append(result)
    else:
        # Parallel execution
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = {
                executor.submit(run_single, combo, seed, results_dir / "grid_sweep"): (combo, seed)
                for combo, seed in jobs
            }

            completed = 0
            for future in as_completed(futures):
                combo, seed = futures[future]
                result = future.result()
                all_results.append(result)
                completed += 1
                if completed % 10 == 0 or completed == len(jobs):
                    print(f"Progress: {completed}/{len(jobs)}", flush=True)

    # Write summary CSV
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=_GRID_SUMMARY_COLUMNS)
        writer.writeheader()
        for row in all_results:
            writer.writerow(asdict(row))

    # Print summary stats
    ok_count = sum(1 for r in all_results if r.status == "ok")
    failed_count = len(all_results) - ok_count
    print(f"\nCompleted {ok_count} runs, failed {failed_count}")
    print(f"Summary saved: {output_path}")

    return all_results


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for grid sweep runner."""
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.experiment.grid_sweep",
        description="Run grid sweep across all demand × hazard × routing × behavior combinations.",
    )
    parser.add_argument(
        "--num-seeds",
        type=int,
        default=20,
        help="Number of stochastic seeds per combination (default: 20)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Parallel worker count (default: CPU count)",
    )
    parser.add_argument(
        "--results-dir",
        default="results/grid_sweep",
        help="Directory for run outputs (default: results/grid_sweep)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Path for summary CSV (default: results/grid_sweep/summary.csv)",
    )

    args = parser.parse_args(argv)

    run_grid_sweep(
        num_seeds=args.num_seeds,
        max_workers=args.workers,
        results_dir=Path(args.results_dir),
        output_path=Path(args.output) if args.output else None,
    )


if __name__ == "__main__":
    main()