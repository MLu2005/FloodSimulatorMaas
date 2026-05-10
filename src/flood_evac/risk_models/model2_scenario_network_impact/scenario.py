from __future__ import annotations

import numpy as np
import pandas as pd

from flood_evac.risk_models.model2_scenario_network_impact.config import ScenarioConfig


def build_initial_activation(nodes: pd.DataFrame, scenario_name: str, scenario: ScenarioConfig) -> tuple[pd.DataFrame, dict]:
    """Build deterministic scenario-specific seed activation and initial impact."""
    out = nodes.copy()
    out["scenario_name"] = scenario_name

    source_types = {str(s).lower() for s in scenario.source_types}
    out["nearest_water_type_norm"] = out["nearest_water_type"].astype(str).str.lower().fillna("unknown")
    out["source_type_eligible"] = out["nearest_water_type_norm"].isin(source_types).astype(int)
    out["distance_to_water"] = out["distance_to_water"].astype(float)
    out["node_static_susceptibility"] = out["node_static_susceptibility"].astype(float)
    out["distance_eligible"] = (out["distance_to_water"] <= scenario.activation_distance_m).astype(int)
    out["susceptibility_eligible"] = (
        out["node_static_susceptibility"] >= scenario.activation_susceptibility_threshold
    ).astype(int)

    if "depression_flag" in out.columns:
        depression_flag = out["depression_flag"].fillna(0).astype(int).clip(lower=0, upper=1)
    else:
        depression_flag = pd.Series(np.zeros(len(out), dtype=int), index=out.index)
    out["depression_flag"] = depression_flag

    if scenario.activation_mode == "binary_threshold":
        depression_ok = (out["depression_flag"] > 0) if scenario.activation_depression_required else pd.Series(True, index=out.index)
        out["activation_basis_flag"] = (
            (out["source_type_eligible"] == 1)
            & (out["distance_eligible"] == 1)
            & (out["susceptibility_eligible"] == 1)
            & depression_ok
        ).astype(int)
        out["seed_score"] = out["activation_basis_flag"].astype(float)
        out["activation_mode"] = "binary_threshold"
        out["activation_rule"] = "source_type&&distance&&susceptibility&&depression_if_required"
    else:
        distance_component = (1.0 - out["distance_to_water"] / float(scenario.activation_distance_m)).clip(lower=0.0, upper=1.0)
        susceptibility_component = out["node_static_susceptibility"].clip(lower=0.0, upper=1.0)
        depression_component = out["depression_flag"].astype(float).clip(lower=0.0, upper=1.0)
        weighted_score = (
            scenario.weighted_seed_distance_weight * distance_component
            + scenario.weighted_seed_susceptibility_weight * susceptibility_component
            + scenario.weighted_seed_depression_weight * depression_component
        )
        weighted_score = weighted_score * out["source_type_eligible"].astype(float)
        out["seed_component_distance"] = distance_component
        out["seed_component_susceptibility"] = susceptibility_component
        out["seed_component_depression"] = depression_component
        out["seed_score"] = weighted_score.clip(lower=0.0, upper=1.0)
        out["activation_basis_flag"] = (out["seed_score"] >= scenario.weighted_seed_threshold).astype(int)
        out["activation_mode"] = "weighted_seed"
        out["activation_rule"] = "weighted(distance,susceptibility,depression)*source_type"

    out["initial_activation_flag"] = out["activation_basis_flag"].astype(int)
    out["initial_impact_score"] = (
        out["seed_score"].where(out["initial_activation_flag"] == 1, 0.0).astype(float).clip(lower=0.0, upper=1.0)
    )

    diag = {
        "activation_mode": scenario.activation_mode,
        "initial_activated_count": int(out["initial_activation_flag"].sum()),
        "initial_activated_fraction": float(out["initial_activation_flag"].mean()),
        "seeds_by_water_type": {
            str(k): int(v)
            for k, v in out.loc[out["initial_activation_flag"] == 1, "nearest_water_type_norm"].value_counts().to_dict().items()
        },
        "seed_score_summary": {
            "min": float(out["seed_score"].min()),
            "max": float(out["seed_score"].max()),
            "mean": float(out["seed_score"].mean()),
            "median": float(out["seed_score"].median()),
        },
    }
    return out, diag

