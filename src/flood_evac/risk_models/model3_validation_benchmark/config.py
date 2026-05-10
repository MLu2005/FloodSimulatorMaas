from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Model3Config:
    model_name: str = "model3_validation_benchmark"
    model_version: str = "1.0.0"

    model1_nodes_input_candidates: tuple[str, ...] = (
        "data/models/model1_static_susceptibility/nodes_static_susceptibility.parquet",
    )
    model1_edges_input_candidates: tuple[str, ...] = (
        "data/models/model1_static_susceptibility/edges_static_susceptibility.parquet",
    )
    model2_nodes_input_candidates: tuple[str, ...] = (
        "data/models/model2_scenario_network_impact/nodes_scenario_impact.parquet",
    )
    model2_edges_input_candidates: tuple[str, ...] = (
        "data/models/model2_scenario_network_impact/edges_scenario_impact.parquet",
    )
    reference_nodes_input_candidates: tuple[str, ...] = (
        "data/reference/flood_validation_nodes.parquet",
        "data/reference/flood_validation_nodes.csv",
    )
    reference_edges_input_candidates: tuple[str, ...] = (
        "data/reference/flood_validation_edges.parquet",
        "data/reference/flood_validation_edges.csv",
    )
    output_dir: str = "data/models/model3_validation_benchmark"

    reference_label_column: str = "ref_flood"
    reference_depth_column: str = "ref_depth"
    model1_score_column: str = "susceptibility_score"
    model2_node_score_column: str = "propagated_impact_score"
    model2_edge_score_column: str = "edge_impact_score"
    model2_scenario_column: str = "scenario_name"

    classification_threshold: float = 0.5
    top_k_fractions: tuple[float, ...] = (0.05, 0.10, 0.20)
    require_model1: bool = False
    require_model2: bool = True
    require_edges: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self) -> None:
        if not (0.0 <= self.classification_threshold <= 1.0):
            raise ValueError("classification_threshold must be in [0, 1]")
        if not self.top_k_fractions:
            raise ValueError("top_k_fractions must not be empty")
        for value in self.top_k_fractions:
            if not (0.0 < value <= 1.0):
                raise ValueError("top_k_fractions must contain values in (0, 1]")
        if not (self.require_model1 or self.require_model2):
            raise ValueError("At least one of require_model1 or require_model2 must be true")

