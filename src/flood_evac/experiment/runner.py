"""
The Experiment Runner

This handles the automated execution for the core research questions
It takes a base configuration, searches through predefined parameter sets, and runs multiple stochastic seeds
for each combination to get statistically significant results

The 5 mandated experiments:
  deterministic vs stochastic flood (homogeneous routing)
  static vs adaptive vs congestion_aware routing strategies
  no intervention vs contraflow/closure interventions
  compliance and information_access sensitivity sweep
  combined routing, intervention, and behavior

Usage:
    runner = ExperimentRunner(base_config, num_seeds=10)
    result = runner.run_experiment("rq1_baseline", overrides)
"""
from __future__ import annotations

import json
import os
import statistics
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.models.data import SimulationResult


@dataclass
class ExperimentResult:
    """
    The results from one completed experiment batch

    Fields:
        experiment_id: Which RQ this was
        num_runs: Total simulation iterations we just processed
        results: The raw `SimulationResult` objects from every single run
        mean_clearance_time: Average ticks to clear the network (None if things failed)
        mean_evacuated: Average headcount of safe agents across all runs
        mean_trapped: Average headcount of trapped agents
        std_clearance_time: How much variance we saw in clearance times
        parameter_sets: The exact tweaks that defined this batch
    """

    experiment_id: str
    num_runs: int
    results: list["SimulationResult"]
    mean_clearance_time: float | None
    mean_evacuated: float
    mean_trapped: float
    std_clearance_time: float | None
    parameter_sets: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class ExperimentRunJob:
    """One patched experiment configuration and seed to run."""

    order: int
    config_payload: dict
    params: dict
    seed: int


@dataclass
class ExperimentRunOutput:
    """Result and index metadata returned by one experiment run job."""

    order: int
    result: "SimulationResult"
    index_row: dict


# writer: Omar
def run_scenario_or_load(
    config: "ScenarioConfig",
    seed: int,
    results_dir: "Path | None" = None,
    scenario_name: str = "unknown",
    force: bool = False,
) -> "SimulationResult":
    """Wrapper around csv_writer.run_or_load that defaults results_dir to Path('results').

    Different signature from csv_writer.run_or_load: results_dir is optional here.
    """
    from flood_evac.output.csv_writer import run_or_load as _run_or_load
    if results_dir is None:
        results_dir = Path("results")
    # Patch seed into config for this run
    patched = config.model_copy(update={"seed": seed})
    return _run_or_load(patched, seed, results_dir, scenario_name, force=force)


def _run_experiment_job(
    job: ExperimentRunJob,
    results_dir: str,
    scenario_name: str,
    experiment_id: str,
    force: bool,
) -> ExperimentRunOutput:
    """Run one experiment job in a worker process."""
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.output.csv_writer import (
        compute_cache_key as _compute_cache_key,
        run_or_load as _run_or_load,
    )

    config = ScenarioConfig.model_validate(job.config_payload)
    patched_config = config.model_copy(update={"seed": job.seed})
    variant = job.params.get("variant", "")
    print(
        f"[experiment start] id={experiment_id} variant={variant} seed={job.seed}",
        flush=True,
    )
    start = time.monotonic()
    result = _run_or_load(
        patched_config,
        job.seed,
        Path(results_dir),
        scenario_name,
        force=force,
    )
    elapsed = time.monotonic() - start
    print(
        (
            f"[experiment done] id={experiment_id} variant={variant} "
            f"seed={job.seed} elapsed_sec={elapsed:.1f} "
            f"clearance={result.clearance_time} evacuated={result.total_evacuated} "
            f"trapped={result.total_trapped}"
        ),
        flush=True,
    )
    return ExperimentRunOutput(
        order=job.order,
        result=result,
        index_row={
            "scenario": scenario_name,
            "experiment_id": experiment_id,
            "variant": job.params.get("variant", ""),
            "params_json": json.dumps(job.params, sort_keys=True),
            "seed": job.seed,
            "config_hash": _compute_cache_key(patched_config, job.seed),
            "clearance_time": "" if result.clearance_time is None else result.clearance_time,
            "total_evacuated": result.total_evacuated,
            "total_trapped": result.total_trapped,
        },
    )


class ExperimentRunner:
    """
    The class that runs massive batches of experiments

    Args:
        base_config: The default scenario configs. We patch this for experiments
        num_seeds: How many parallel universes (stochastic runs) to test per parameter combo
    """

    # writer: Omar
    def __init__(
        self,
        base_config: "ScenarioConfig",
        num_seeds: int = 5,
        scenario_name: str = "unknown",
        results_dir: "Path | None" = None,
        force: bool = False,
        max_workers: int = 1,
    ) -> None:
        self._base_config = base_config
        self._num_seeds = num_seeds
        self._scenario_name = scenario_name
        self._results_dir = Path("results") if results_dir is None else results_dir
        self._force = force
        self._max_workers = max(1, max_workers)

    # writer: Omar
    def _patch_config(self, config_patch: dict) -> "ScenarioConfig":
        """
        Takes a base config and merges our experiment overrides into it

        Args:
            config_patch: A dictionary of the exact settings we want to forcefully overwrite

        Returns:
            A new patched `ScenarioConfig` ready for the engine
        """
        base_dict = self._base_config.model_dump()
        for key, value in config_patch.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                base_dict[key].update(value)
            else:
                base_dict[key] = value
        from flood_evac.config.models import ScenarioConfig
        return ScenarioConfig.model_validate(base_dict)

    # writer: Omar
    def run_experiment(self, experiment_id: str, overrides: list[dict]) -> ExperimentResult:
        """
        Execute one specific experiment and aggregate all the data

        Args:
            experiment_id: A unique identifier 
            overrides: The list of config variations we're testing against the baseline

        Returns:
            The final `ExperimentResult` containing all aggregated stats
        """
        jobs, parameter_sets = self._build_run_jobs(overrides)

        if self._max_workers > 1 and len(jobs) > 1:
            run_outputs = self._run_jobs_parallel(experiment_id, jobs)
        else:
            run_outputs = self._run_jobs_serial(experiment_id, jobs)

        all_results = [output.result for output in run_outputs]
        for output in run_outputs:
            self._append_index_row(output.index_row)

        num_runs = len(all_results)
        clearance_times = [r.clearance_time for r in all_results if r.clearance_time is not None]

        mean_clearance = statistics.mean(clearance_times) if clearance_times else None
        std_clearance = statistics.stdev(clearance_times) if len(clearance_times) >= 2 else None
        mean_evacuated = statistics.mean(r.total_evacuated for r in all_results) if all_results else 0.0
        mean_trapped = statistics.mean(r.total_trapped for r in all_results) if all_results else 0.0

        return ExperimentResult(
            experiment_id=experiment_id,
            num_runs=num_runs,
            results=all_results,
            mean_clearance_time=mean_clearance,
            mean_evacuated=mean_evacuated,
            mean_trapped=mean_trapped,
            std_clearance_time=std_clearance,
            parameter_sets=parameter_sets,
        )

    def _build_run_jobs(self, overrides: list[dict]) -> tuple[list[ExperimentRunJob], list[dict]]:
        """Expand override blocks and seeds into concrete run jobs."""
        jobs: list[ExperimentRunJob] = []
        parameter_sets: list[dict] = []
        order = 0

        for override in overrides:
            config = self._patch_config(override.get("config_patch", {}))
            params = override.get("params", {})
            parameter_sets.append(params)
            for seed in range(self._num_seeds):
                jobs.append(
                    ExperimentRunJob(
                        order=order,
                        config_payload=config.model_dump(mode="json"),
                        params=params,
                        seed=seed,
                    )
                )
                order += 1
        return jobs, parameter_sets

    def _run_jobs_serial(
        self,
        experiment_id: str,
        jobs: list[ExperimentRunJob],
    ) -> list[ExperimentRunOutput]:
        """Run experiment jobs in the current process."""
        return [
            _run_experiment_job(
                job,
                str(self._results_dir),
                self._scenario_name,
                experiment_id,
                self._force,
            )
            for job in jobs
        ]

    def _run_jobs_parallel(
        self,
        experiment_id: str,
        jobs: list[ExperimentRunJob],
    ) -> list[ExperimentRunOutput]:
        """Run experiment jobs across worker processes and preserve job order."""
        worker_count = min(self._max_workers, len(jobs), os.cpu_count() or 1)
        outputs: list[ExperimentRunOutput] = []
        try:
            with ProcessPoolExecutor(max_workers=worker_count) as executor:
                futures = [
                    executor.submit(
                        _run_experiment_job,
                        job,
                        str(self._results_dir),
                        self._scenario_name,
                        experiment_id,
                        self._force,
                    )
                    for job in jobs
                ]
                for future in as_completed(futures):
                    outputs.append(future.result())
        except OSError:
            outputs = self._run_jobs_serial(experiment_id, jobs)
        outputs.sort(key=lambda output: output.order)
        return outputs

    def _append_index_row(self, row: dict) -> None:
        """Append one run to results/index.csv from the parent process."""
        from flood_evac.output.csv_writer import append_index_row as _append_index_row

        _append_index_row(self._results_dir, row)

