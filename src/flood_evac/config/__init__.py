"""
Public API for the flood_evac.config package

Re-exports all Pydantic v2 configuration models, ScenarioConfigError,
and ScenarioLoader for use by downstream simulation phases
"""
from flood_evac.config.loader import ScenarioLoader
from flood_evac.config.experiment import ExperimentConfig
from flood_evac.config.models import (
    BehaviorConfig,
    CapacityAddition,
    DemandConfig,
    DemandEntry,
    EmergencyLink,
    FloodEvent,
    GeneratedDemandConfig,
    HazardConfig,
    ImpactType,
    InterventionConfig,
    NetworkConfig,
    OutputConfig,
    RoutingConfig,
    ScenarioConfig,
    ScenarioConfigError,
    SimulationConfig,
    StochasticHazardConfig,
    WeightedOrigin,
)

__all__ = [
    "BehaviorConfig",
    "CapacityAddition",
    "DemandConfig",
    "DemandEntry",
    "EmergencyLink",
    "ExperimentConfig",
    "FloodEvent",
    "GeneratedDemandConfig",
    "HazardConfig",
    "ImpactType",
    "InterventionConfig",
    "NetworkConfig",
    "OutputConfig",
    "RoutingConfig",
    "ScenarioConfig",
    "ScenarioConfigError",
    "ScenarioLoader",
    "SimulationConfig",
    "StochasticHazardConfig",
    "WeightedOrigin",
]
