"""Run multiple scenario YAML files concurrently.

This module is intentionally separate from the main ``python -m flood_evac`` CLI.
Use it when comparing several scenario files or seeds without changing the
standard single-scenario and experiment commands.
"""
from __future__ import annotations

import argparse
import csv
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter

from flood_evac.config.loader import ScenarioLoader
from flood_evac.experiment.runner import run_scenario_or_load


@dataclass(frozen=True)
class ScenarioRunJob:
    """One scenario/seed run request."""

    scenario_path: str
    seed: int

    @property
    def scenario_name(self) -> str:
        return Path(self.scenario_path).stem


@dataclass
class ScenarioRunSummary:
    """Compact result row for comparing scenario runs."""

    scenario: str
    scenario_path: str
    seed: int
    status: str
    clearance_time: int | None = None
    total_evacuated: int | None = None
    total_trapped: int | None = None
    mean_travel_time: float | None = None
    num_ticks: int | None = None
    wallclock_sec: float | None = None
    error: str = ""


_SUMMARY_COLUMNS = [
    "scenario",
    "scenario_path",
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


def build_jobs(scenario_paths: list[Path | str], num_seeds: int) -> list[ScenarioRunJob]:
    """Expand scenario paths and seed count into runnable jobs."""
    if num_seeds < 1:
        raise ValueError("num_seeds must be at least 1")
    return [
        ScenarioRunJob(scenario_path=str(Path(path)), seed=seed)
        for path in scenario_paths
        for seed in range(num_seeds)
    ]


def _run_one(job: ScenarioRunJob, results_dir: str, force: bool) -> ScenarioRunSummary:
    """Run one job and return a small summary instead of the full result object."""
    t0 = perf_counter()
    try:
        config = ScenarioLoader.load(Path(job.scenario_path))
        result = run_scenario_or_load(
            config=config,
            seed=job.seed,
            results_dir=Path(results_dir),
            scenario_name=job.scenario_name,
            force=force,
        )
        return ScenarioRunSummary(
            scenario=job.scenario_name,
            scenario_path=job.scenario_path,
            seed=job.seed,
            status="ok",
            clearance_time=result.clearance_time,
            total_evacuated=result.total_evacuated,
            total_trapped=result.total_trapped,
            mean_travel_time=result.mean_travel_time,
            num_ticks=len(result.snapshots),
            wallclock_sec=perf_counter() - t0,
        )
    except Exception as exc:
        return ScenarioRunSummary(
            scenario=job.scenario_name,
            scenario_path=job.scenario_path,
            seed=job.seed,
            status="failed",
            wallclock_sec=perf_counter() - t0,
            error=f"{type(exc).__name__}: {exc}",
        )


def write_summary_csv(rows: list[ScenarioRunSummary], path: Path) -> Path:
    """Write comparison rows to a CSV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=_SUMMARY_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))
    return path


def run_scenarios(
    scenario_paths: list[Path | str],
    *,
    num_seeds: int = 1,
    max_workers: int | None = None,
    results_dir: Path | str = Path("results"),
    force: bool = False,
    summary_path: Path | str | None = None,
    progress: bool = False,
) -> list[ScenarioRunSummary]:
    """Run scenario files, optionally in parallel, and write a summary CSV."""
    jobs = build_jobs(scenario_paths, num_seeds)
    if not jobs:
        return []

    results_dir = Path(results_dir)
    worker_count = max_workers or min(len(jobs), os.cpu_count() or 1)
    worker_count = max(1, worker_count)

    if worker_count == 1:
        rows = _run_jobs_serial(jobs, results_dir, force, progress)
    else:
        rows = []
        try:
            with ProcessPoolExecutor(max_workers=worker_count) as executor:
                futures = [
                    executor.submit(_run_one, job, str(results_dir), force)
                    for job in jobs
                ]
                for future in as_completed(futures):
                    row = future.result()
                    rows.append(row)
                    if progress:
                        print(_format_row(row), flush=True)
        except OSError as exc:
            if progress:
                print(
                    f"Parallel execution unavailable ({type(exc).__name__}: {exc}); "
                    "falling back to serial.",
                    flush=True,
                )
            rows = _run_jobs_serial(jobs, results_dir, force, progress)

    rows.sort(key=lambda row: (row.scenario, row.seed))
    output_path = Path(summary_path) if summary_path is not None else results_dir / "scenario_runs_summary.csv"
    write_summary_csv(rows, output_path)
    return rows


def _run_jobs_serial(
    jobs: list[ScenarioRunJob],
    results_dir: Path,
    force: bool,
    progress: bool,
) -> list[ScenarioRunSummary]:
    """Run jobs in-process, optionally printing one line per completed job."""
    rows = []
    for job in jobs:
        row = _run_one(job, str(results_dir), force)
        rows.append(row)
        if progress:
            print(_format_row(row), flush=True)
    return rows


def _format_row(row: ScenarioRunSummary) -> str:
    """Return one compact progress/summary line for a completed job."""
    return (
        f"{row.status:6} {row.scenario} seed={row.seed} "
        f"evacuated={row.total_evacuated} trapped={row.total_trapped} "
        f"clearance={row.clearance_time}"
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.experiment.parallel_runner",
        description="Run several scenario YAML files concurrently.",
    )
    parser.add_argument("scenarios", nargs="+", help="Scenario YAML files to run")
    parser.add_argument("--num-seeds", type=int, default=1, help="Run seeds 0..N-1")
    parser.add_argument("--workers", type=int, default=None, help="Parallel worker count")
    parser.add_argument("--results-dir", default="results", help="Directory for run outputs")
    parser.add_argument("--summary", default=None, help="Optional summary CSV path")
    parser.add_argument("--force", action="store_true", help="Bypass cached run outputs")
    return parser


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for parallel scenario comparisons."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    rows = run_scenarios(
        args.scenarios,
        num_seeds=args.num_seeds,
        max_workers=args.workers,
        results_dir=args.results_dir,
        force=args.force,
        summary_path=args.summary,
        progress=True,
    )
    ok_count = sum(1 for row in rows if row.status == "ok")
    failed_count = len(rows) - ok_count
    summary_path = args.summary or str(Path(args.results_dir) / "scenario_runs_summary.csv")
    print(f"Completed {ok_count} run(s), failed {failed_count}.")
    print(f"Summary saved: {summary_path}")


if __name__ == "__main__":
    main()
