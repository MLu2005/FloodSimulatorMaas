"""Experiment runner for the flood evacuation simulation engine.

Public API:
- ExperimentResult: aggregated output from one batch experiment sweep
- ExperimentRunner: orchestrates batch sweeps over the 5 research experiments
- build_simulation: factory assembling SimulationEngine from ScenarioConfig
"""
from flood_evac.experiment.factory import build_simulation
from flood_evac.experiment.runner import ExperimentResult, ExperimentRunner

__all__ = ["ExperimentResult", "ExperimentRunner", "build_simulation"]
