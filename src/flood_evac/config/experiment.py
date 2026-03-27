"""
Experiment configuration models for the flood evacuation simulation engine.

ExperimentConfig defines the schema for experiment YAML files used by the CLI.
It maps to ExperimentRunner.run_experiment() overrides format.

Deferred (v2 scope):
- Experiment YAML version migration
- Per-experiment seed override
"""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ExperimentOverride(BaseModel):
    """A single parameter override for one experiment condition."""

    model_config = ConfigDict(extra="forbid")

    params: dict = Field(
        description="Human-readable parameter labels for this override condition"
    )
    config_patch: dict = Field(
        description="Nested dict of ScenarioConfig field overrides"
    )


class ExperimentEntry(BaseModel):
    """One named experiment with a list of parameter override conditions."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(description="Unique experiment identifier")
    overrides: list[ExperimentOverride] = Field(
        description="List of parameter combinations to sweep over"
    )


class ExperimentConfig(BaseModel):
    """Root model for experiment YAML files."""

    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(
        description="Path to the base scenario YAML file"
    )
    num_seeds: int = Field(
        default=5,
        ge=1,
        description="Number of random seeds per parameter combination",
    )
    experiments: list[ExperimentEntry] = Field(
        description="List of experiment entries to run"
    )
