from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ScenarioConfig:
    activation_mode: str = "binary_threshold"  # binary_threshold | weighted_seed
    source_types: tuple[str, ...] = ("river", "canal", "natural_water")
    activation_distance_m: float = 120.0
    activation_susceptibility_threshold: float = 0.45
    activation_depression_required: bool = False

    weighted_seed_threshold: float = 0.45
    weighted_seed_distance_weight: float = 0.45
    weighted_seed_susceptibility_weight: float = 0.45
    weighted_seed_depression_weight: float = 0.10

    propagation_mode: str = "attenuated_diffusion"  # threshold_cascade | attenuated_diffusion
    max_propagation_steps: int = 6
    propagation_attenuation: float = 0.80
    propagation_susceptibility_threshold: float = 0.35
    cascade_activation_threshold: float = 0.38
    diffusion_min_increment: float = 1e-3
    edge_penalty_weight: float = 0.60
    node_susceptibility_influence: float = 0.55

    node_impact_threshold: float = 0.25
    node_class_thresholds: tuple[float, ...] = (0.2, 0.4, 0.65, 0.85)

    edge_degraded_threshold: float = 0.35
    edge_closed_threshold: float = 0.70
    endpoint_high_impact_threshold: float = 0.70
    edge_score_weight_max_endpoint: float = 0.45
    edge_score_weight_mean_endpoint: float = 0.35
    edge_score_weight_edge_susceptibility: float = 0.20

    travel_time_multiplier_open: float = 1.0
    travel_time_multiplier_degraded: float = 1.5
    travel_time_multiplier_closed: float = 99.0

    origin_node_ids: tuple[int, ...] = ()
    compute_path_inflation: bool = True
    path_inflation_sample_pairs: int = 150
    compute_edge_betweenness_loss: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def validate(self) -> None:
        if self.activation_mode not in {"binary_threshold", "weighted_seed"}:
            raise ValueError("activation_mode must be 'binary_threshold' or 'weighted_seed'")
        if not self.source_types:
            raise ValueError("source_types must not be empty")
        if self.propagation_mode not in {"threshold_cascade", "attenuated_diffusion"}:
            raise ValueError("propagation_mode must be 'threshold_cascade' or 'attenuated_diffusion'")
        if self.activation_distance_m <= 0:
            raise ValueError("activation_distance_m must be > 0")
        if self.max_propagation_steps < 0:
            raise ValueError("max_propagation_steps must be >= 0")
        if not (0 < self.propagation_attenuation <= 1):
            raise ValueError("propagation_attenuation must be in (0, 1]")
        for name, value in (
            ("activation_susceptibility_threshold", self.activation_susceptibility_threshold),
            ("weighted_seed_threshold", self.weighted_seed_threshold),
            ("propagation_susceptibility_threshold", self.propagation_susceptibility_threshold),
            ("cascade_activation_threshold", self.cascade_activation_threshold),
            ("node_impact_threshold", self.node_impact_threshold),
            ("edge_degraded_threshold", self.edge_degraded_threshold),
            ("edge_closed_threshold", self.edge_closed_threshold),
            ("endpoint_high_impact_threshold", self.endpoint_high_impact_threshold),
        ):
            if not (0 <= value <= 1):
                raise ValueError(f"{name} must be in [0,1]")
        if self.edge_closed_threshold < self.edge_degraded_threshold:
            raise ValueError("edge_closed_threshold must be >= edge_degraded_threshold")
        if len(self.node_class_thresholds) != 4:
            raise ValueError("node_class_thresholds must contain 4 ascending values")
        if tuple(sorted(self.node_class_thresholds)) != self.node_class_thresholds:
            raise ValueError("node_class_thresholds must be ascending")
        seed_weight_sum = (
            self.weighted_seed_distance_weight
            + self.weighted_seed_susceptibility_weight
            + self.weighted_seed_depression_weight
        )
        if abs(seed_weight_sum - 1.0) > 1e-9:
            raise ValueError(f"weighted seed weights must sum to 1.0, got {seed_weight_sum:.6f}")
        edge_weight_sum = (
            self.edge_score_weight_max_endpoint
            + self.edge_score_weight_mean_endpoint
            + self.edge_score_weight_edge_susceptibility
        )
        if abs(edge_weight_sum - 1.0) > 1e-9:
            raise ValueError(f"edge impact weights must sum to 1.0, got {edge_weight_sum:.6f}")
        if self.diffusion_min_increment < 0:
            raise ValueError("diffusion_min_increment must be >= 0")
        if self.path_inflation_sample_pairs < 1:
            raise ValueError("path_inflation_sample_pairs must be >= 1")
        if self.travel_time_multiplier_open <= 0:
            raise ValueError("travel_time_multiplier_open must be > 0")
        if self.travel_time_multiplier_degraded < self.travel_time_multiplier_open:
            raise ValueError("travel_time_multiplier_degraded must be >= travel_time_multiplier_open")
        if self.travel_time_multiplier_closed <= self.travel_time_multiplier_degraded:
            raise ValueError("travel_time_multiplier_closed must be > travel_time_multiplier_degraded")


def _default_scenarios() -> dict[str, ScenarioConfig]:
    return {
        "low_river": ScenarioConfig(
            activation_mode="binary_threshold",
            source_types=("river",),
            activation_distance_m=90.0,
            activation_susceptibility_threshold=0.40,
            propagation_mode="threshold_cascade",
            max_propagation_steps=4,
            propagation_attenuation=0.85,
            edge_degraded_threshold=0.32,
            edge_closed_threshold=0.65,
            travel_time_multiplier_degraded=1.35,
        ),
        "medium_river": ScenarioConfig(
            activation_mode="weighted_seed",
            source_types=("river", "canal"),
            activation_distance_m=140.0,
            weighted_seed_threshold=0.42,
            propagation_mode="attenuated_diffusion",
            max_propagation_steps=6,
            propagation_attenuation=0.80,
            edge_degraded_threshold=0.35,
            edge_closed_threshold=0.70,
            travel_time_multiplier_degraded=1.5,
        ),
        "extreme_river": ScenarioConfig(
            activation_mode="weighted_seed",
            source_types=("river", "canal", "natural_water"),
            activation_distance_m=220.0,
            weighted_seed_threshold=0.35,
            propagation_mode="attenuated_diffusion",
            max_propagation_steps=9,
            propagation_attenuation=0.88,
            edge_degraded_threshold=0.30,
            edge_closed_threshold=0.62,
            travel_time_multiplier_degraded=1.8,
        ),
        "canal_local": ScenarioConfig(
            activation_mode="binary_threshold",
            source_types=("canal",),
            activation_distance_m=80.0,
            activation_susceptibility_threshold=0.50,
            propagation_mode="threshold_cascade",
            max_propagation_steps=3,
            propagation_attenuation=0.72,
            edge_degraded_threshold=0.38,
            edge_closed_threshold=0.74,
            travel_time_multiplier_degraded=1.4,
        ),
        "combined_high_water": ScenarioConfig(
            activation_mode="weighted_seed",
            source_types=("river", "canal", "natural_water"),
            activation_distance_m=180.0,
            weighted_seed_threshold=0.38,
            propagation_mode="attenuated_diffusion",
            max_propagation_steps=8,
            propagation_attenuation=0.84,
            edge_degraded_threshold=0.30,
            edge_closed_threshold=0.66,
            travel_time_multiplier_degraded=1.7,
        ),
    }


@dataclass(frozen=True)
class Model2Config:
    model_name: str = "model2_scenario_network_impact"
    model_version: str = "2.0.0"

    node_input_candidates: tuple[str, ...] = (
        "data/core/nodes.parquet",
        "data/processed/canonical_nodes.parquet",
    )
    edge_input_candidates: tuple[str, ...] = (
        "data/core/edges.parquet",
        "data/processed/canonical_edges.parquet",
    )
    model1_nodes_input_candidates: tuple[str, ...] = (
        "data/models/model1_static_susceptibility/nodes_static_susceptibility.parquet",
    )
    model1_edges_input_candidates: tuple[str, ...] = (
        "data/models/model1_static_susceptibility/edges_static_susceptibility.parquet",
    )
    water_input_candidates: tuple[str, ...] = ("data/layers/water.parquet",)
    output_dir: str = "data/models/model2_scenario_network_impact"

    scenarios: dict[str, ScenarioConfig] = field(default_factory=_default_scenarios)
    selected_scenarios: tuple[str, ...] = ()

    travel_time_column_candidates: tuple[str, ...] = (
        "travel_time_sec",
        "travel_time_s",
        "travel_time",
        "length_m",
        "length",
    )
    deterministic_seed: int = 42
    export_geojson: bool = True
    export_preview_png: bool = True
    preview_max_records: int = 80_000

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["scenarios"] = {name: sc.to_dict() for name, sc in self.scenarios.items()}
        return payload

    def scenario_names(self) -> list[str]:
        if self.selected_scenarios:
            return list(self.selected_scenarios)
        return list(self.scenarios.keys())

    def validate(self) -> None:
        if self.preview_max_records < 1:
            raise ValueError("preview_max_records must be >= 1")
        if not self.scenarios:
            raise ValueError("scenarios cannot be empty")
        unknown_selected = [s for s in self.selected_scenarios if s not in self.scenarios]
        if unknown_selected:
            raise ValueError(f"selected_scenarios not found in scenarios: {unknown_selected}")
        for name, sc in self.scenarios.items():
            if not name.strip():
                raise ValueError("scenario names cannot be empty")
            sc.validate()

    @classmethod
    def from_yaml(cls, path: str | Path) -> Model2Config:
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"Model2 config YAML not found: {p}")
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise ValueError("Model2 config YAML must contain a mapping at top-level")

        allowed_top = {
            "model_name",
            "model_version",
            "node_input_candidates",
            "edge_input_candidates",
            "model1_nodes_input_candidates",
            "model1_edges_input_candidates",
            "water_input_candidates",
            "output_dir",
            "scenarios",
            "selected_scenarios",
            "travel_time_column_candidates",
            "deterministic_seed",
            "export_geojson",
            "export_preview_png",
            "preview_max_records",
        }
        unknown_top = set(raw.keys()) - allowed_top
        if unknown_top:
            raise ValueError(f"Unknown config keys: {sorted(unknown_top)}")

        base = cls()
        scenario_defs = raw.get("scenarios", None)
        scenarios: dict[str, ScenarioConfig]
        if scenario_defs is None:
            scenarios = base.scenarios
        else:
            if not isinstance(scenario_defs, dict) or not scenario_defs:
                raise ValueError("scenarios must be a non-empty mapping")
            scenarios = {}
            for name, payload in scenario_defs.items():
                if not isinstance(payload, dict):
                    raise ValueError(f"Scenario '{name}' must be a mapping")
                scenarios[name] = _scenario_from_mapping(payload)

        cfg = cls(
            model_name=str(raw.get("model_name", base.model_name)),
            model_version=str(raw.get("model_version", base.model_version)),
            node_input_candidates=tuple(raw.get("node_input_candidates", base.node_input_candidates)),
            edge_input_candidates=tuple(raw.get("edge_input_candidates", base.edge_input_candidates)),
            model1_nodes_input_candidates=tuple(
                raw.get("model1_nodes_input_candidates", base.model1_nodes_input_candidates)
            ),
            model1_edges_input_candidates=tuple(
                raw.get("model1_edges_input_candidates", base.model1_edges_input_candidates)
            ),
            water_input_candidates=tuple(raw.get("water_input_candidates", base.water_input_candidates)),
            output_dir=str(raw.get("output_dir", base.output_dir)),
            scenarios=scenarios,
            selected_scenarios=tuple(raw.get("selected_scenarios", base.selected_scenarios)),
            travel_time_column_candidates=tuple(
                raw.get("travel_time_column_candidates", base.travel_time_column_candidates)
            ),
            deterministic_seed=int(raw.get("deterministic_seed", base.deterministic_seed)),
            export_geojson=bool(raw.get("export_geojson", base.export_geojson)),
            export_preview_png=bool(raw.get("export_preview_png", base.export_preview_png)),
            preview_max_records=int(raw.get("preview_max_records", base.preview_max_records)),
        )
        cfg.validate()
        return cfg


def _scenario_from_mapping(payload: dict[str, Any]) -> ScenarioConfig:
    allowed = set(ScenarioConfig.__dataclass_fields__.keys())
    unknown = set(payload.keys()) - allowed
    if unknown:
        raise ValueError(f"Unknown scenario keys: {sorted(unknown)}")
    kwargs = dict(payload)
    for key in ("source_types", "node_class_thresholds", "origin_node_ids"):
        if key in kwargs and kwargs[key] is not None:
            kwargs[key] = tuple(kwargs[key])
    return ScenarioConfig(**kwargs)

