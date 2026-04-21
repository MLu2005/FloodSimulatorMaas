from __future__ import annotations

import numpy as np
import pandas as pd

from flood_evac.risk_models.model2_scenario_network_impact.config import ScenarioConfig


def _node_impact_class(scores: pd.Series, thresholds: tuple[float, ...]) -> pd.Series:
    t1, t2, t3, t4 = [float(t) for t in thresholds]
    bins = [-np.inf, t1, t2, t3, t4, np.inf]
    labels = ["none", "low", "medium", "high", "severe"]
    return pd.cut(scores.astype(float), bins=bins, labels=labels, include_lowest=True).astype(str)


def assign_node_impact_states(nodes_propagated: pd.DataFrame, scenario: ScenarioConfig) -> pd.DataFrame:
    out = nodes_propagated.copy()
    out["propagated_impact_score"] = out["propagated_impact_score"].astype(float).clip(0.0, 1.0)
    out["impact_class"] = _node_impact_class(out["propagated_impact_score"], scenario.node_class_thresholds)
    out["impacted_flag"] = (
        (out["propagated_impact_score"] >= scenario.node_impact_threshold) | (out["impact_class"] != "none")
    ).astype(int)
    return out


def _detect_endpoint_cols(edges: pd.DataFrame) -> tuple[str, str]:
    if {"u", "v"}.issubset(edges.columns):
        return "u", "v"
    if {"source", "target"}.issubset(edges.columns):
        return "source", "target"
    raise ValueError("edges require either (u,v) or (source,target) columns")


def assign_edge_impact_states(nodes_impacted: pd.DataFrame, edges: pd.DataFrame, scenario: ScenarioConfig) -> pd.DataFrame:
    out = edges.copy()
    out["edge_static_susceptibility"] = out["edge_static_susceptibility"].astype(float).clip(0.0, 1.0)
    src_col, dst_col = _detect_endpoint_cols(out)

    node_score_map = nodes_impacted.set_index("node_id")["propagated_impact_score"].astype(float).to_dict()
    node_flag_map = nodes_impacted.set_index("node_id")["impacted_flag"].astype(int).to_dict()

    out["source_impact_score"] = out[src_col].astype(int).map(node_score_map).fillna(0.0).astype(float)
    out["target_impact_score"] = out[dst_col].astype(int).map(node_score_map).fillna(0.0).astype(float)
    out["source_impacted"] = out[src_col].astype(int).map(node_flag_map).fillna(0).astype(int)
    out["target_impacted"] = out[dst_col].astype(int).map(node_flag_map).fillna(0).astype(int)

    endpoint_max = out[["source_impact_score", "target_impact_score"]].max(axis=1)
    endpoint_mean = out[["source_impact_score", "target_impact_score"]].mean(axis=1)
    out["edge_impact_score"] = (
        scenario.edge_score_weight_max_endpoint * endpoint_max
        + scenario.edge_score_weight_mean_endpoint * endpoint_mean
        + scenario.edge_score_weight_edge_susceptibility * out["edge_static_susceptibility"]
    ).astype(float).clip(0.0, 1.0)

    both_high = (
        (out["source_impact_score"] >= scenario.endpoint_high_impact_threshold)
        & (out["target_impact_score"] >= scenario.endpoint_high_impact_threshold)
    )
    score_closed = out["edge_impact_score"] >= scenario.edge_closed_threshold
    out["closure_flag"] = (score_closed | both_high).astype(int)

    degraded_signal = (
        (out["edge_impact_score"] >= scenario.edge_degraded_threshold)
        | (out["source_impacted"] == 1)
        | (out["target_impacted"] == 1)
    )
    out["edge_status"] = np.where(out["closure_flag"] == 1, "closed", np.where(degraded_signal, "degraded", "open"))

    out["travel_time_multiplier"] = np.where(
        out["edge_status"] == "closed",
        scenario.travel_time_multiplier_closed,
        np.where(
            out["edge_status"] == "degraded",
            scenario.travel_time_multiplier_degraded,
            scenario.travel_time_multiplier_open,
        ),
    ).astype(float)

    out["status_trigger"] = np.where(
        out["edge_status"] == "closed",
        np.where(both_high, "both_endpoints_high", "edge_score_closed_threshold"),
        np.where(
            out["edge_status"] == "degraded",
            "edge_score_or_endpoint_impacted",
            "below_thresholds",
        ),
    )
    return out

