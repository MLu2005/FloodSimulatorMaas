"""
The big red button for the flood evacuation simulation engine.

This handles parsing our command-line arguments and deciding whether we're 
running a single vanilla scenario or a massive batch of experiments.

Usage::

    python -m flood_evac --config scenario.yaml
    python -m flood_evac --experiment experiment.yaml
"""
from __future__ import annotations

import argparse
from pathlib import Path


# writer: Omar
def _build_parser() -> argparse.ArgumentParser:
    """Wire up the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac",
        description="Flood evacuation simulation engine CLI",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--config",
        metavar="SCENARIO_YAML",
        help="Path to scenario YAML for a single simulation",
    )
    group.add_argument(
        "--experiment",
        metavar="EXPERIMENT_YAML",
        help="Path to experiment YAML for a batch experiment run",
    )
    parser.add_argument(
        "--force-rerun",
        action="store_true",
        default=False,
        help="Re-run even if cached results exist",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Parallel worker count for experiment batches",
    )
    parser.add_argument(
        "--results-dir",
        default="results",
        help="Directory for run folders and index.csv",
    )
    return parser


def _run_single(config_path: str, *, force: bool = False, results_dir: str = "results") -> None:
    """Load up a single scenario YAML and let the engine rip."""
    from flood_evac.config.loader import ScenarioLoader
    from flood_evac.output.csv_writer import compute_cache_key, run_or_load

    config = ScenarioLoader.load(Path(config_path))
    scenario_name = Path(config_path).stem
    results_path = Path(results_dir)
    result = run_or_load(
        config,
        seed=config.seed,
        results_dir=results_path,
        scenario_name=scenario_name,
        force=force,
    )
    run_dir = results_path / f"{scenario_name}__seed{config.seed}__{compute_cache_key(config, config.seed)}"

    print("=" * 60)
    print("Simulation complete")
    print(f"  Clearance time : {result.clearance_time} ticks")
    print(f"  Total evacuated: {result.total_evacuated}")
    print(f"  Total trapped  : {result.total_trapped}")
    if result.mean_travel_time is not None:
        print(f"  Mean travel time: {result.mean_travel_time:.1f}s")
    if result.bottleneck_edges:
        print(f"  Top bottleneck edges: {result.bottleneck_edges[:5]}")
    print(f"  Results saved  : {run_dir}")
    print("=" * 60)


def _run_experiment(
    experiment_path: str,
    *,
    force: bool = False,
    workers: int = 1,
    results_dir: str = "results",
) -> None:
    """Load an experiment YAML, patch the configs, and run the whole batch."""
    import yaml

    from flood_evac.config.experiment import ExperimentConfig
    from flood_evac.config.loader import ScenarioLoader
    from flood_evac.experiment.runner import ExperimentRunner

    with open(experiment_path, "r") as handle:
        raw = yaml.safe_load(handle)
    exp_config = ExperimentConfig.model_validate(raw)

    base_config = ScenarioLoader.load(Path(exp_config.scenario))
    results_path = Path(results_dir)
    runner = ExperimentRunner(
        base_config,
        num_seeds=exp_config.num_seeds,
        scenario_name=Path(exp_config.scenario).stem,
        results_dir=results_path,
        force=force,
        max_workers=workers,
    )

    print("=" * 60)
    print(
        f"Running {len(exp_config.experiments)} experiment(s), "
        f"{exp_config.num_seeds} seed(s) each, "
        f"{max(1, workers)} worker(s), "
        f"results_dir={results_path}"
    )
    for entry in exp_config.experiments:
        overrides = [override.model_dump() for override in entry.overrides]
        result = runner.run_experiment(entry.id, overrides)
        print(f"\n  [{entry.id}] {result.num_runs} run(s)")
        print(f"    Mean evacuated     : {result.mean_evacuated:.1f}")
        print(f"    Mean trapped       : {result.mean_trapped:.1f}")
        if result.mean_clearance_time is not None:
            print(f"    Mean clearance time: {result.mean_clearance_time:.1f} ticks")
    print("=" * 60)


# writer: Omar
def main(argv: list[str] | None = None) -> None:
    """Figure out what the user wants and route them to the right execution flow."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.config:
        _run_single(args.config, force=args.force_rerun, results_dir=args.results_dir)
    else:
        _run_experiment(
            args.experiment,
            force=args.force_rerun,
            workers=args.workers,
            results_dir=args.results_dir,
        )


if __name__ == "__main__":
    main()
