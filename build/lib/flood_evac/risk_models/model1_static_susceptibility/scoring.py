from __future__ import annotations

import pandas as pd

from flood_evac.risk_models.base.classification import classify_scores
from flood_evac.risk_models.model1_static_susceptibility.config import Model1Config
from flood_evac.risk_models.model1_static_susceptibility.features import apply_weighted_score

NODE_SCORE_FEATURES = [
    "low_absolute_elevation_score",
    "local_relative_lowness_score",
    "low_local_percentile_score",
    "water_proximity_score",
    "low_slope_score",
    "depression_score",
    "neighborhood_lowland_score",
    "water_type_exposure_score",
]
EDGE_SCORE_FEATURES = [
    "endpoint_susceptibility_mean",
    "endpoint_susceptibility_max",
    "low_edge_elevation_score",
    "water_proximity_edge_score",
    "low_slope_edge_score",
]


def score_nodes(features_df: pd.DataFrame, cfg: Model1Config) -> pd.DataFrame:
    out = apply_weighted_score(features_df, NODE_SCORE_FEATURES, cfg.node_weights)
    out["susceptibility_class"] = classify_scores(
        out["susceptibility_score"],
        method=cfg.classification_method,
        fixed_thresholds=cfg.classification_fixed_thresholds,
    )
    return out


def score_edges(features_df: pd.DataFrame, cfg: Model1Config) -> pd.DataFrame:
    out = apply_weighted_score(features_df, EDGE_SCORE_FEATURES, cfg.edge_weights)
    out["susceptibility_class"] = classify_scores(
        out["susceptibility_score"],
        method=cfg.classification_method,
        fixed_thresholds=cfg.classification_fixed_thresholds,
    )
    return out
