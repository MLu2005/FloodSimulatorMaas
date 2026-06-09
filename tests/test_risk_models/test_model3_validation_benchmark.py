# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.model3_validation_benchmark.config import Model3Config
from flood_evac.risk_models.model3_validation_benchmark.metrics import (
    binary_classification_metrics,
    roc_auc_score,
    top_k_overlap,
)
from flood_evac.risk_models.model3_validation_benchmark.model import run_validation_benchmark


def _workspace_tmp_dir() -> Path:
    path = Path("data") / "processed" / f"_model3_test_{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def test_binary_metrics_and_auc_are_computed():
    labels = pd.Series([1, 1, 0, 0])
    scores = pd.Series([0.9, 0.8, 0.2, 0.1])

    binary = binary_classification_metrics(labels, scores, threshold=0.5)

    assert binary["true_positive"] == 2
    assert binary["false_positive"] == 0
    assert binary["f1"] == 1.0
    assert binary["iou"] == 1.0
    assert roc_auc_score(labels, scores) == 1.0


def test_top_k_overlap_reports_capture():
    labels = pd.Series([1, 0, 1, 0, 0])
    scores = pd.Series([0.95, 0.90, 0.80, 0.2, 0.1])

    overlap = top_k_overlap(labels, scores, fractions=(0.4,))

    assert overlap["top_40_percent"]["k"] == 2
    assert overlap["top_40_percent"]["hits"] == 1
    assert overlap["top_40_percent"]["hit_rate"] == 0.5


def test_end_to_end_validation_benchmark():
    tmp_dir = _workspace_tmp_dir()
    out_dir = tmp_dir / "out"

    model1_nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3, 4],
            "susceptibility_score": [0.9, 0.7, 0.2, 0.1],
        }
    )
    model1_edges = pd.DataFrame(
        {
            "edge_id": [10, 11, 12],
            "susceptibility_score": [0.8, 0.4, 0.1],
        }
    )
    model2_nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3, 4, 1, 2, 3, 4],
            "scenario_name": ["medium"] * 4 + ["extreme"] * 4,
            "propagated_impact_score": [0.8, 0.6, 0.1, 0.2, 0.95, 0.85, 0.4, 0.3],
        }
    )
    model2_edges = pd.DataFrame(
        {
            "edge_id": [10, 11, 12, 10, 11, 12],
            "scenario_name": ["medium"] * 3 + ["extreme"] * 3,
            "edge_impact_score": [0.7, 0.3, 0.1, 0.9, 0.6, 0.2],
        }
    )
    reference_nodes = pd.DataFrame(
        {
            "node_id": [1, 2, 3, 4],
            "ref_flood": [1, 1, 0, 0],
            "ref_depth": [1.5, 0.8, 0.0, 0.0],
        }
    )
    reference_edges = pd.DataFrame(
        {
            "edge_id": [10, 11, 12],
            "ref_flood": [1, 0, 0],
            "ref_depth": [1.0, 0.0, 0.0],
        }
    )

    m1n_path = tmp_dir / "model1_nodes.parquet"
    m1e_path = tmp_dir / "model1_edges.parquet"
    m2n_path = tmp_dir / "model2_nodes.parquet"
    m2e_path = tmp_dir / "model2_edges.parquet"
    refn_path = tmp_dir / "reference_nodes.parquet"
    refe_path = tmp_dir / "reference_edges.parquet"
    model1_nodes.to_parquet(m1n_path, index=False)
    model1_edges.to_parquet(m1e_path, index=False)
    model2_nodes.to_parquet(m2n_path, index=False)
    model2_edges.to_parquet(m2e_path, index=False)
    reference_nodes.to_parquet(refn_path, index=False)
    reference_edges.to_parquet(refe_path, index=False)

    cfg = Model3Config(
        model1_nodes_input_candidates=(str(m1n_path),),
        model1_edges_input_candidates=(str(m1e_path),),
        model2_nodes_input_candidates=(str(m2n_path),),
        model2_edges_input_candidates=(str(m2e_path),),
        reference_nodes_input_candidates=(str(refn_path),),
        reference_edges_input_candidates=(str(refe_path),),
        output_dir=str(out_dir),
        require_model1=True,
        require_model2=True,
        require_edges=True,
    )

    result = run_validation_benchmark(cfg)

    assert result.model_name == "model3_validation_benchmark"
    assert (out_dir / "validation_metrics.json").exists()
    assert (out_dir / "diagnostics.json").exists()
    assert (out_dir / "metadata.json").exists()
    metrics = json.loads((out_dir / "validation_metrics.json").read_text(encoding="utf-8"))
    assert "model1_nodes" in metrics
    assert "model2_nodes__medium" in metrics
    assert "model2_edges__extreme" in metrics
    assert metrics["model2_nodes__extreme"]["roc_auc"] == 1.0

    shutil.rmtree(tmp_dir, ignore_errors=True)

