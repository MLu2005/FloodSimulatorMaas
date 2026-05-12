"""Experiment runner for the flood evacuation simulation engine.

Public API:
- ExperimentResult: aggregated output from one batch experiment sweep
- ExperimentRunner: orchestrates batch sweeps over the 5 research experiments
- run_scenarios: runs several scenario files concurrently for comparison
- build_simulation: factory assembling SimulationEngine from ScenarioConfig
"""
from flood_evac.experiment.factory import build_simulation
from flood_evac.experiment.runner import ExperimentResult, ExperimentRunner

__all__ = ["ExperimentResult", "ExperimentRunner", "build_simulation", "run_scenarios"]


def __getattr__(name: str):
    if name == "run_scenarios":
        from flood_evac.experiment.parallel_runner import run_scenarios
        return run_scenarios
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
