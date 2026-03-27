"""
ExperimentRunner: batch execution of the 5 research question experiments.

Automates parameter sweeps over stochastic seeds and aggregates SimulationResult
outputs into ExperimentResult objects for statistical analysis (OUT-03).

5 mandated experiments:
  rq1_baseline    — deterministic vs stochastic flood (homogeneous routing)
  rq3_routing     — static vs adaptive vs congestion_aware routing strategies
  rq4_intervention — no intervention vs contraflow/closure interventions
  rq5_behavior    — compliance and information_access sensitivity sweep
  rq35_interaction — combined routing × intervention × behavior

Usage:
    runner = ExperimentRunner(base_config, num_seeds=10)
    results = runner.run_all()

Deferred (v2 scope):
- Parallel seed execution (multiprocessing)
- Result persistence to disk (CSV/JSON)
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.models.data import SimulationResult


@dataclass
class ExperimentResult:
    """Aggregated output from one batch experiment sweep.

    Fields:
        experiment_id: Unique experiment name (e.g. 'rq3_routing').
        num_runs: Total simulation runs (num_overrides × num_seeds).
        results: All individual SimulationResult objects.
        mean_clearance_time: Mean clearance tick across runs (None if none cleared).
        mean_evacuated: Mean total_evacuated agents per run.
        mean_trapped: Mean total_trapped agents per run.
        std_clearance_time: Std dev of clearance ticks (None if < 2 cleared runs).
        parameter_sets: Parameter dict used for each run group.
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
    """Run one simulation from a ScenarioConfig with a given seed.

    Assembles all components via build_simulation() factory and calls run().

    Args:
        config: Fully-specified ScenarioConfig (already patched for experiment).
        seed: Random seed for this run.

    Returns:
        SimulationResult from SimulationEngine.run().
    """
    # Patch seed into config for this run
    patched = config.model_copy(update={"seed": seed})
    from flood_evac.experiment.factory import build_simulation
    engine = build_simulation(patched, seed)
    return engine.run()


class ExperimentRunner:
    """Runs batch experiments sweeping parameters over multiple stochastic seeds.

    Args:
        base_config: ScenarioConfig providing the baseline network, demand, and defaults.
        num_seeds: Number of random seeds to run per parameter combination.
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

    def __init__(self, base_config: "ScenarioConfig", num_seeds: int = 5) -> None:
        self._base_config = base_config
        self._num_seeds = num_seeds

    def _patch_config(self, config_patch: dict) -> "ScenarioConfig":
        """Apply a nested override dict to the base config (Pydantic v2 safe).

        Args:
            config_patch: Dict of field overrides (may be nested for sub-configs).

        Returns:
            New ScenarioConfig with patches applied.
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
        """Run one experiment: each override × num_seeds, aggregate results.

        Args:
            experiment_id: Unique name for this experiment.
            overrides: List of dicts with 'params' (label) and 'config_patch' (overrides).

        Returns:
            ExperimentResult with aggregated statistics.
        """
        all_results = []
        parameter_sets = []

        for override in overrides:
            config = self._patch_config(override.get("config_patch", {}))
            parameter_sets.append(override.get("params", {}))
            for seed in range(self._num_seeds):
                result = run_single_simulation(config, seed)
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
        """Run all 5 predefined experiments and return keyed results.

        Returns:
            Dict mapping experiment_id → ExperimentResult.
        """
        return {
            exp_id: self.run_experiment(exp_id, overrides)
            for exp_id, overrides in self._EXPERIMENTS.items()
        }
