from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Model1Config:
    model_name: str = "model1_static_susceptibility"
    model_version: str = "1.0.0"

    node_input_candidates: tuple[str, ...] = (
        "data/dtm/terrain_merged/output/nodes_with_terrain_merged.parquet",
        "data/dtm/ahn4/output/nodes_with_ahn.parquet",
        "data/core/nodes.parquet",
    )
    edge_input_candidates: tuple[str, ...] = (
        "data/dtm/terrain_merged/output/edges_with_terrain_merged.parquet",
        "data/dtm/ahn4/output/edges_with_ahn.parquet",
        "data/core/edges.parquet",
    )
    water_input_candidates: tuple[str, ...] = (
        "data/layers/water.parquet",
    )
    output_dir: str = "data/models/model1_static_susceptibility"

    neighborhood_mode: str = "graph"  # graph | spatial
    graph_hops: int = 1
    spatial_k: int = 12
    graph_min_mean_degree: float = 1.2

    water_connectivity_threshold_m: float = 25.0
    water_distance_cap_m: float = 500.0

    depression_neighbor_fraction_threshold: float = 0.6
    depression_delta_threshold_m: float = 0.5
    lowland_global_percentile: float = 0.30

    classification_method: str = "quantile"  # quantile | fixed | jenks
    classification_fixed_thresholds: tuple[float, ...] = (0.2, 0.4, 0.6, 0.8)

    node_weights: dict[str, float] = field(
        default_factory=lambda: {
            "low_absolute_elevation_score": 0.15,
            "local_relative_lowness_score": 0.20,
            "low_local_percentile_score": 0.10,
            "water_proximity_score": 0.20,
            "low_slope_score": 0.10,
            "depression_score": 0.15,
            "neighborhood_lowland_score": 0.05,
            "water_type_exposure_score": 0.05,
        }
    )
    edge_weights: dict[str, float] = field(
        default_factory=lambda: {
            "endpoint_susceptibility_mean": 0.30,
            "endpoint_susceptibility_max": 0.20,
            "low_edge_elevation_score": 0.20,
            "water_proximity_edge_score": 0.20,
            "low_slope_edge_score": 0.10,
        }
    )

    water_type_exposure_map: dict[str, float] = field(
        default_factory=lambda: {
            "river": 1.0,
            "canal": 0.8,
            "natural_water": 0.65,
            "unknown": 0.5,
        }
    )
    export_geojson: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self) -> None:
        if self.neighborhood_mode not in {"graph", "spatial"}:
            raise ValueError("neighborhood_mode must be 'graph' or 'spatial'")
        if self.classification_method not in {"quantile", "fixed", "jenks"}:
            raise ValueError("classification_method must be one of: quantile, fixed, jenks")
        if self.graph_hops < 1:
            raise ValueError("graph_hops must be >= 1")
        if self.spatial_k < 1:
            raise ValueError("spatial_k must be >= 1")
        if self.water_distance_cap_m <= 0:
            raise ValueError("water_distance_cap_m must be > 0")
        if not (0 < self.lowland_global_percentile < 1):
            raise ValueError("lowland_global_percentile must be in (0,1)")
        if len(self.classification_fixed_thresholds) != 4:
            raise ValueError("classification_fixed_thresholds must contain 4 values")
        for name, w in (("node_weights", self.node_weights), ("edge_weights", self.edge_weights)):
            total = sum(float(v) for v in w.values())
            if abs(total - 1.0) > 1e-9:
                raise ValueError(f"{name} must sum to 1.0, got {total:.6f}")
