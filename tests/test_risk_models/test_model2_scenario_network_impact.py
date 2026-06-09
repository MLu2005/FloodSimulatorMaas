# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.model2_scenario_network_impact.config import Model2Config, ScenarioConfig
from flood_evac.risk_models.model2_scenario_network_impact.impact import (
    assign_edge_impact_states,
    assign_node_impact_states,
)
from flood_evac.risk_models.model2_scenario_network_impact.metrics import compute_scenario_metrics
from flood_evac.risk_models.model2_scenario_network_impact.model import run_scenario_network_impact
from flood_evac.risk_models.model2_scenario_network_impact.propagation import propagate_impacts
from flood_evac.risk_models.model2_scenario_network_impact.scenario import build_initial_activation


def _toy_nodes() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "node_id": [1, 2, 3, 4],
            "x": [0.0, 1.0, 2.0, 3.0],
            "y": [0.0, 0.0, 0.0, 0.0],
            "node_static_susceptibility": [0.9, 0.7, 0.6, 0.3],
            "distance_to_water": [20.0, 40.0, 100.0, 500.0],
            "nearest_water_type": ["river", "river", "canal", "unknown"],
            "depression_flag": [1, 0, 0, 0],
        }
    )


def _toy_edges() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "edge_id": [10, 11, 12],
            "u": [1, 2, 3],
            "v": [2, 3, 4],
            "length_m": [10.0, 10.0, 10.0],
            "edge_static_susceptibility": [0.8, 0.4, 0.2],
        }
    )


def _workspace_tmp_dir() -> Path:
    path = Path("data") / "processed" / f"_model2_test_{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_config_from_yaml_and_validation():
    tmp_dir = _workspace_tmp_dir()
    cfg_path = tmp_dir / "m2.yaml"
    cfg_path.write_text(
        """
model_name: model2_custom
selected_scenarios: [tiny]
scenarios:
  tiny:
    activation_mode: binary_threshold
    source_types: [river]
    activation_distance_m: 100.0
    activation_susceptibility_threshold: 0.5
""",
        encoding="utf-8",
    )
    cfg = Model2Config.from_yaml(cfg_path)
    assert cfg.model_name == "model2_custom"
    assert cfg.scenario_names() == ["tiny"]
    assert cfg.scenarios["tiny"].activation_mode == "binary_threshold"
    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_activation_logic_modes():
    nodes = _toy_nodes()
    binary = ScenarioConfig(
        activation_mode="binary_threshold",
        source_types=("river",),
        activation_distance_m=50.0,
        activation_susceptibility_threshold=0.8,
    )
    seeded_binary, _ = build_initial_activation(nodes, "s", binary)
    assert seeded_binary["initial_activation_flag"].tolist() == [1, 0, 0, 0]

    weighted = ScenarioConfig(
        activation_mode="weighted_seed",
        source_types=("river", "canal"),
        activation_distance_m=120.0,
        weighted_seed_threshold=0.35,
    )
    seeded_weighted, _ = build_initial_activation(nodes, "s", weighted)
    assert int(seeded_weighted["initial_activation_flag"].sum()) >= 2


def test_propagation_is_deterministic():
    nodes = _toy_nodes()
    edges = _toy_edges()
    scenario = ScenarioConfig(
        activation_mode="binary_threshold",
        source_types=("river",),
        activation_distance_m=60.0,
        activation_susceptibility_threshold=0.6,
        propagation_mode="attenuated_diffusion",
        max_propagation_steps=4,
        propagation_attenuation=0.9,
    )
    seeded, _ = build_initial_activation(nodes, "demo", scenario)
    p1, _ = propagate_impacts(seeded, edges, scenario)
    p2, _ = propagate_impacts(seeded, edges, scenario)
    assert p1["propagated_impact_score"].tolist() == p2["propagated_impact_score"].tolist()


def test_edge_status_assignment():
    scenario = ScenarioConfig(
        edge_degraded_threshold=0.2,
        edge_closed_threshold=0.8,
        endpoint_high_impact_threshold=0.8,
    )
    nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3],
            "propagated_impact_score": [0.9, 0.85, 0.1],
            "impact_class": ["severe", "severe", "none"],
            "impacted_flag": [1, 1, 0],
        }
    )
    edges = pd.DataFrame(
        {
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 3],
            "edge_static_susceptibility": [0.6, 0.2],
        }
    )
    impacted = assign_edge_impact_states(nodes, edges, scenario)
    assert impacted.loc[impacted["edge_id"] == 1, "edge_status"].iloc[0] == "closed"
    assert impacted.loc[impacted["edge_id"] == 2, "edge_status"].iloc[0] == "degraded"


def test_metrics_generation():
    scenario = ScenarioConfig(origin_node_ids=(1,), compute_path_inflation=True, path_inflation_sample_pairs=10)
    nodes = pd.DataFrame({"node_id": [1, 2, 3], "impacted_flag": [1, 1, 0]})
    edges = pd.DataFrame(
        {
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 3],
            "length_m": [5.0, 5.0],
            "edge_status": ["degraded", "closed"],
            "travel_time_multiplier": [1.5, 99.0],
        }
    )
    metrics = compute_scenario_metrics(
        nodes=nodes,
        edges=edges,
        scenario_name="s1",
        scenario=scenario,
        travel_time_column_candidates=("length_m",),
        deterministic_seed=1,
    )
    assert metrics["scenario_name"] == "s1"
    assert metrics["edge_metrics"]["num_closed_edges"] == 1


def test_end_to_end_run():
    tmp_dir = _workspace_tmp_dir()
    nodes = pd.DataFrame({"node_id": [1, 2, 3], "x": [0.0, 1.0, 2.0], "y": [0.0, 0.0, 0.0]})
    edges = pd.DataFrame({"edge_id": [10, 11], "u": [1, 2], "v": [2, 3], "length_m": [10.0, 10.0]})
    model1_nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3],
            "susceptibility_score": [0.9, 0.7, 0.2],
            "distance_to_water": [10.0, 50.0, 500.0],
            "nearest_water_type": ["river", "river", "unknown"],
            "depression_flag": [1, 0, 0],
        }
    )
    model1_edges = pd.DataFrame({"edge_id": [10, 11], "susceptibility_score": [0.8, 0.3]})

    nodes_path = tmp_dir / "nodes.parquet"
    edges_path = tmp_dir / "edges.parquet"
    m1n_path = tmp_dir / "m1_nodes.parquet"
    m1e_path = tmp_dir / "m1_edges.parquet"
    out_dir = tmp_dir / "out"
    nodes.to_parquet(nodes_path, index=False)
    edges.to_parquet(edges_path, index=False)
    model1_nodes.to_parquet(m1n_path, index=False)
    model1_edges.to_parquet(m1e_path, index=False)

    cfg = Model2Config(
        node_input_candidates=(str(nodes_path),),
        edge_input_candidates=(str(edges_path),),
        model1_nodes_input_candidates=(str(m1n_path),),
        model1_edges_input_candidates=(str(m1e_path),),
        output_dir=str(out_dir),
        selected_scenarios=("low_river",),
        export_geojson=False,
        export_preview_png=False,
    )
    result = run_scenario_network_impact(cfg)
    assert result.model_name == "model2_scenario_network_impact"
    assert (out_dir / "nodes_scenario_impact.parquet").exists()
    assert (out_dir / "edges_scenario_impact.parquet").exists()
    assert (out_dir / "scenario_metrics.json").exists()
    payload = json.loads((out_dir / "scenario_metrics.json").read_text(encoding="utf-8"))
    assert "low_river" in payload
    shutil.rmtree(tmp_dir, ignore_errors=True)
