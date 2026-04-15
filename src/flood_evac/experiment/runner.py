"""
The Experiment Runner

This handles the automated batch execution for the core research questions
It takes a base configuration, sweeps through predefined parameter sets (like
routing strategies or compliance levels), and runs multiple stochastic seeds
for each combination to get statistically significant results

The 5 mandated experiments:
  deterministic vs stochastic flood (homogeneous routing)
  static vs adaptive vs congestion_aware routing strategies
  no intervention vs contraflow/closure interventions
  compliance and information_access sensitivity sweep
  combined routing, intervention, and behavior

Usage:
    runner = ExperimentRunner(base_config, num_seeds=10)
    results = runner.run_all()
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.models.data import SimulationResult


@dataclass
class ExperimentResult:
    """
    The rolled-up results from one completed experiment batch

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


def run_single_simulation(config: "ScenarioConfig", seed: int) -> "SimulationResult":
    """
    Fire up the factory and run a single simulation instance

    Args:
        config: The exact configuration describing this specific run
        seed: The RNG seed to use for stochastic chaos

    Returns:
        The final `SimulationResult` after the engine finishes processing
    """
    # Patch seed into config for this run
    patched = config.model_copy(update={"seed": seed})
    from flood_evac.experiment.factory import build_simulation
    engine = build_simulation(patched, seed)
    return engine.run()


def run_or_load(
    config: "ScenarioConfig",
    seed: int,
    results_dir: "Path | None" = None,
    scenario_name: str = "unknown",
    force: bool = False,
) -> "SimulationResult":
    """Thin wrapper defaulting results_dir to Path('results'). Delegates to csv_writer.

    D-02: runner-layer wrapper per CONTEXT.md. Callers (ExperimentRunner, George's sweep
    harness) use this instead of csv_writer.run_or_load directly so they get the sensible
    default for results_dir without coupling to the output package's path conventions.
    """
    from flood_evac.output.csv_writer import run_or_load as _run_or_load
    if results_dir is None:
        results_dir = Path("results")
    # Patch seed into config for this run (matches run_single_simulation's behavior)
    patched = config.model_copy(update={"seed": seed})
    return _run_or_load(patched, seed, results_dir, scenario_name, force=force)


class ExperimentRunner:
    """
    The orchestrator that runs massive batches of experiments

    Args:
        base_config: The default "vanilla" scenario configs. We patch this for experiments
        num_seeds: How many parallel universes (stochastic runs) to test per parameter combo
    """

    # 5 predefined experiment definitions: name → list of parameter override sets
    _EXPERIMENTS: dict[str, list[dict]] = {
        "rq1_baseline": [
            {"params": {"mode": "deterministic"}, "config_patch": {"hazard": {"stochastic": None}}},
            {"params": {"mode": "stochastic"}, "config_patch": {"hazard": {"stochastic": {"severity_level": 0.3, "susceptibility_source": "data/layers/water.parquet", "num_seeds": 5}}}},
        ],
        "rq3_routing": [
            {"params": {"routing": "static"}, "config_patch": {"routing": {"strategy": "static"}}},
            {"params": {"routing": "adaptive"}, "config_patch": {"routing": {"strategy": "adaptive"}}},
            {"params": {"routing": "congestion_aware"}, "config_patch": {"routing": {"strategy": "congestion_aware"}}},
        ],
        "rq4_intervention": [
            {"params": {"intervention": "none"}, "config_patch": {"interventions": {"capacity_additions": [], "emergency_links": [], "contraflow_edges": [], "closures": []}}},
            {"params": {"intervention": "contraflow"}, "config_patch": {"interventions": {"contraflow_edges": [1], "capacity_additions": [], "emergency_links": [], "closures": []}}},
        ],
        "rq5_behavior": [
            {"params": {"compliance": 0.25, "info_access": 0.5}, "config_patch": {"behavior": {"mode": "heterogeneous", "compliance_rate": 0.25, "information_access": 0.5}}},
            {"params": {"compliance": 0.5, "info_access": 0.5}, "config_patch": {"behavior": {"mode": "heterogeneous", "compliance_rate": 0.5, "information_access": 0.5}}},
            {"params": {"compliance": 0.75, "info_access": 0.75}, "config_patch": {"behavior": {"mode": "heterogeneous", "compliance_rate": 0.75, "information_access": 0.75}}},
            {"params": {"compliance": 1.0, "info_access": 1.0}, "config_patch": {"behavior": {"mode": "homogeneous", "compliance_rate": 1.0, "information_access": 1.0}}},
        ],
        "rq35_interaction": [
            {"params": {"routing": "adaptive", "compliance": 0.5, "intervention": "contraflow"}, "config_patch": {"routing": {"strategy": "adaptive"}, "behavior": {"mode": "heterogeneous", "compliance_rate": 0.5, "information_access": 0.5}, "interventions": {"contraflow_edges": [1], "capacity_additions": [], "emergency_links": [], "closures": []}}},
            {"params": {"routing": "congestion_aware", "compliance": 1.0, "intervention": "none"}, "config_patch": {"routing": {"strategy": "congestion_aware"}, "behavior": {"mode": "homogeneous", "compliance_rate": 1.0, "information_access": 1.0}, "interventions": {"capacity_additions": [], "emergency_links": [], "contraflow_edges": [], "closures": []}}},
        ],
    }

    def __init__(
        self,
        base_config: "ScenarioConfig",
        num_seeds: int = 5,
        scenario_name: str = "unknown",
        results_dir: "Path | None" = None,
        force: bool = False,
    ) -> None:
        self._base_config = base_config
        self._num_seeds = num_seeds
        self._scenario_name = scenario_name
        self._results_dir = Path("results") if results_dir is None else results_dir
        self._force = force

    def _patch_config(self, config_patch: dict) -> "ScenarioConfig":
        """
        Takes a base config and deeply merges our experiment overrides into it

        Args:
            config_patch: A dictionary of the exact settings we want to forcefully overwrite

        Returns:
            A shiny new patched `ScenarioConfig` ready for the engine
        """
        base_dict = self._base_config.model_dump()
        for key, value in config_patch.items():
            if isinstance(value, dict) and key in base_dict and isinstance(base_dict[key], dict):
                base_dict[key].update(value)
            else:
                base_dict[key] = value
        from flood_evac.config.models import ScenarioConfig
        return ScenarioConfig.model_validate(base_dict)

    def run_experiment(self, experiment_id: str, overrides: list[dict]) -> ExperimentResult:
        """
        Execute one specific experiment and aggregate all the data

        Args:
            experiment_id: A unique identifier 
            overrides: The list of config variations we're testing against the baseline

        Returns:
            The final `ExperimentResult` containing all aggregated stats
        """
        all_results = []
        parameter_sets = []

        from flood_evac.output.csv_writer import (
            run_or_load as _run_or_load,
            append_index_row as _append_index_row,
            compute_cache_key as _compute_cache_key,
        )

        for override in overrides:
            config = self._patch_config(override.get("config_patch", {}))
            parameter_sets.append(override.get("params", {}))
            for seed in range(self._num_seeds):
                # Patch seed into config (matches run_single_simulation behavior)
                patched_config = config.model_copy(update={"seed": seed})
                result = _run_or_load(
                    patched_config, seed, self._results_dir,
                    self._scenario_name, force=self._force,
                )
                _append_index_row(self._results_dir, {
                    "scenario": self._scenario_name,
                    "experiment_id": experiment_id,
                    "seed": seed,
                    "config_hash": _compute_cache_key(patched_config, seed),
                    "clearance_time": "" if result.clearance_time is None else result.clearance_time,
                    "total_evacuated": result.total_evacuated,
                    "total_trapped": result.total_trapped,
                })
                all_results.append(result)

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

    def run_all(self) -> dict[str, ExperimentResult]:
        """
        Brute force loop through all 5 predefined research question experiments

        Returns:
            A dictionary tracking each experiment ID to its final statistical result
        """
        return {
            exp_id: self.run_experiment(exp_id, overrides)
            for exp_id, overrides in self._EXPERIMENTS.items()
        }
