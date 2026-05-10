from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.base.diagnostics import score_distribution, summarize_scores
from flood_evac.risk_models.base.metadata import build_run_metadata, hash_config
from flood_evac.risk_models.base.types import RiskResult
from flood_evac.risk_models.model2_scenario_network_impact.config import Model2Config
from flood_evac.risk_models.model2_scenario_network_impact.impact import (
    assign_edge_impact_states,
    assign_node_impact_states,
)
from flood_evac.risk_models.model2_scenario_network_impact.io import (
    build_model2_inputs,
    load_inputs,
    validate_inputs,
    write_outputs,
)
from flood_evac.risk_models.model2_scenario_network_impact.metrics import compute_scenario_metrics
from flood_evac.risk_models.model2_scenario_network_impact.propagation import propagate_impacts
from flood_evac.risk_models.model2_scenario_network_impact.scenario import build_initial_activation

LOGGER = logging.getLogger(__name__)


def _select_node_output_columns(nodes: pd.DataFrame) -> list[str]:
    preferred = [
        "node_id",
        "scenario_name",
        "x",
        "y",
        "geometry",
        "node_static_susceptibility",
        "distance_to_water",
        "nearest_water_type",
        "depression_flag",
        "activation_mode",
        "activation_rule",
        "source_type_eligible",
        "distance_eligible",
        "susceptibility_eligible",
        "seed_score",
        "initial_activation_flag",
        "initial_impact_score",
        "propagated_impact_score",
        "propagation_mode",
        "propagation_hop_depth",
        "upstream_contrib_sum",
        "upstream_contrib_max",
        "upstream_contrib_count",
        "impact_class",
        "impacted_flag",
        "model_name",
        "model_version",
        "config_hash",
    ]
    return [c for c in preferred if c in nodes.columns]


def _select_edge_output_columns(edges: pd.DataFrame) -> list[str]:
    preferred = [
        "edge_id",
        "scenario_name",
        "u",
        "v",
        "source",
        "target",
        "geometry",
        "edge_static_susceptibility",
        "source_impacted",
        "target_impacted",
        "source_impact_score",
        "target_impact_score",
        "edge_impact_score",
        "edge_status",
        "status_trigger",
        "travel_time_multiplier",
        "closure_flag",
        "model_name",
        "model_version",
        "config_hash",
    ]
    return [c for c in preferred if c in edges.columns]


def _scenario_warning(nodes: pd.DataFrame, edges: pd.DataFrame) -> list[str]:
    warnings: list[str] = []
    impacted_frac = float(nodes["impacted_flag"].mean())
    closed_frac = float((edges["edge_status"] == "closed").mean())
    if impacted_frac <= 0.01:
        warnings.append("Very low activation: <=1% of nodes impacted")
    if impacted_frac >= 0.95:
        warnings.append("Near-total activation: >=95% of nodes impacted")
    if closed_frac <= 0.005:
        warnings.append("Very low closure: <=0.5% edges closed")
    if closed_frac >= 0.80:
        warnings.append("High closure: >=80% edges closed")
    return warnings


def run_scenario_network_impact(cfg: Model2Config | None = None) -> RiskResult:
    cfg = cfg or Model2Config()
    cfg.validate()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    loaded = load_inputs(cfg)
    validate_inputs(loaded)
    nodes_base, edges_base = build_model2_inputs(loaded)

    scenario_names = cfg.scenario_names()
    LOGGER.info("Running Model 2 for scenarios=%s", ",".join(scenario_names))

    config_hash = hash_config(cfg.to_dict())
    nodes_out_all: list[pd.DataFrame] = []
    edges_out_all: list[pd.DataFrame] = []
    scenario_metrics: dict[str, dict] = {}
    scenario_diagnostics: dict[str, dict] = {}

    for scenario_name in scenario_names:
        scenario_cfg = cfg.scenarios[scenario_name]
        nodes_seeded, activation_diag = build_initial_activation(nodes_base, scenario_name, scenario_cfg)
        nodes_prop, propagation_diag = propagate_impacts(nodes_seeded, edges_base, scenario_cfg)
        nodes_imp = assign_node_impact_states(nodes_prop, scenario_cfg)
        edges_imp = assign_edge_impact_states(nodes_imp, edges_base, scenario_cfg)

        nodes_imp["scenario_name"] = scenario_name
        edges_imp["scenario_name"] = scenario_name
        nodes_imp["model_name"] = cfg.model_name
        nodes_imp["model_version"] = cfg.model_version
        nodes_imp["config_hash"] = config_hash
        edges_imp["model_name"] = cfg.model_name
        edges_imp["model_version"] = cfg.model_version
        edges_imp["config_hash"] = config_hash

        metrics = compute_scenario_metrics(
            nodes=nodes_imp,
            edges=edges_imp,
            scenario_name=scenario_name,
            scenario=scenario_cfg,
            travel_time_column_candidates=cfg.travel_time_column_candidates,
            deterministic_seed=cfg.deterministic_seed,
        )
        scenario_metrics[scenario_name] = metrics

        scenario_diagnostics[scenario_name] = {
            "scenario_parameters": scenario_cfg.to_dict(),
            "activation": activation_diag,
            "propagation": propagation_diag,
            "node_impact_distribution": score_distribution(nodes_imp["propagated_impact_score"]),
            "node_class_counts": summarize_scores(nodes_imp["impact_class"]),
            "edge_status_counts": summarize_scores(edges_imp["edge_status"]),
            "top_impacted_nodes": (
                nodes_imp.sort_values("propagated_impact_score", ascending=False)
                .head(10)[["node_id", "propagated_impact_score", "impact_class"]]
                .to_dict(orient="records")
            ),
            "top_impacted_edges": (
                edges_imp.sort_values("edge_impact_score", ascending=False)
                .head(10)[["edge_id", "edge_impact_score", "edge_status"]]
                .to_dict(orient="records")
            ),
            "warnings": _scenario_warning(nodes_imp, edges_imp),
        }

        nodes_out_all.append(nodes_imp[_select_node_output_columns(nodes_imp)])
        edges_out_all.append(edges_imp[_select_edge_output_columns(edges_imp)])
        LOGGER.info(
            "Scenario %s complete: impacted_nodes=%s closed_edges=%s",
            scenario_name,
            int(nodes_imp["impacted_flag"].sum()),
            int((edges_imp["edge_status"] == "closed").sum()),
        )

    nodes_all = pd.concat(nodes_out_all, axis=0, ignore_index=True)
    edges_all = pd.concat(edges_out_all, axis=0, ignore_index=True)

    diagnostics = {
        "model_name": cfg.model_name,
        "model_version": cfg.model_version,
        "scenario_order": scenario_names,
        "scenario_diagnostics": scenario_diagnostics,
        "global_counts": {
            "nodes_per_scenario": int(len(nodes_base)),
            "edges_per_scenario": int(len(edges_base)),
            "rows_nodes_output": int(len(nodes_all)),
            "rows_edges_output": int(len(edges_all)),
        },
    }

    metadata = build_run_metadata(cfg.model_name)
    metadata.update(
        {
            "model_version": cfg.model_version,
            "config_hash": config_hash,
            "config": cfg.to_dict(),
            "input_paths": {
                "nodes": str(loaded.nodes_path),
                "edges": str(loaded.edges_path),
                "model1_nodes": str(loaded.model1_nodes_path),
                "model1_edges": str(loaded.model1_edges_path),
                "water": str(loaded.water_path) if loaded.water_path else None,
            },
            "assumptions": [
                "Model 2 is graph-based scenario impact propagation and not hydraulic simulation.",
                "Propagation uses deterministic attenuation by hops and edge susceptibility penalties.",
                "Edge status is assigned from endpoint impacts plus static edge susceptibility.",
                "Accessibility metrics are topology/path based on closed/degraded network states.",
            ],
        }
    )

    output_paths = write_outputs(
        nodes_all=nodes_all,
        edges_all=edges_all,
        scenario_metrics=scenario_metrics,
        diagnostics=diagnostics,
        metadata=metadata,
        cfg=cfg,
    )
    metadata["output_paths"] = output_paths

    # Persist metadata with output_paths without rewriting all assets.
    from flood_evac.risk_models.base.io import write_json

    write_json(metadata, Path(cfg.output_dir) / "metadata.json")
    return RiskResult(model_name=cfg.model_name, num_edges=int(len(edges_all)), output_path=str(cfg.output_dir))


def run_model(cfg: Model2Config | None = None) -> RiskResult:
    """Backward-compatible alias."""
    return run_scenario_network_impact(cfg)
