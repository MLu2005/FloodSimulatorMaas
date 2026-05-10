from __future__ import annotations

import logging
from pathlib import Path

from flood_evac.risk_models.base.metadata import build_run_metadata, hash_config
from flood_evac.risk_models.base.types import RiskResult
from flood_evac.risk_models.model3_validation_benchmark.config import Model3Config
from flood_evac.risk_models.model3_validation_benchmark.io import (
    build_validation_tables,
    load_inputs,
    validate_inputs,
    write_outputs,
)
from flood_evac.risk_models.model3_validation_benchmark.metrics import validation_metric_bundle

LOGGER = logging.getLogger(__name__)


def run_validation_benchmark(cfg: Model3Config | None = None) -> RiskResult:
    cfg = cfg or Model3Config()
    cfg.validate()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    loaded = load_inputs(cfg)
    validate_inputs(loaded, cfg)
    tables = build_validation_tables(loaded, cfg)

    metrics = {}
    for name, table in tables.items():
        score_col = _score_column_for_table(name, cfg)
        metrics[name] = validation_metric_bundle(
            table,
            score_column=score_col,
            label_column=cfg.reference_label_column,
            threshold=cfg.classification_threshold,
            top_k_fractions=cfg.top_k_fractions,
            depth_column=cfg.reference_depth_column,
        )

    diagnostics = {
        "model_name": cfg.model_name,
        "model_version": cfg.model_version,
        "input_paths": loaded.paths,
        "tables": {
            name: {
                "rows": int(len(table)),
                "reference_positive": int(table[cfg.reference_label_column].sum()),
                "columns": list(table.columns),
            }
            for name, table in tables.items()
        },
        "warnings": _warnings(metrics),
    }
    metadata = build_run_metadata(cfg.model_name)
    metadata.update(
        {
            "model_version": cfg.model_version,
            "config_hash": hash_config(cfg.to_dict()),
            "config": cfg.to_dict(),
            "input_paths": loaded.paths,
            "assumptions": [
                "Model 3 benchmarks simpler model outputs against external reference labels.",
                "Reference labels are treated as binary flooded/non-flooded validation targets.",
                "Metrics evaluate screening agreement, not hydraulic correctness of the reference.",
                "Model 1 comparisons are external validation of susceptibility, not proof of inundation physics.",
            ],
        }
    )

    output_paths = write_outputs(tables, metrics, diagnostics, metadata, cfg)
    LOGGER.info("Model 3 complete: validation_tables=%s output_dir=%s", len(tables), cfg.output_dir)
    return RiskResult(model_name=cfg.model_name, num_edges=int(_num_edge_rows(tables)), output_path=str(Path(cfg.output_dir)))


def run_model(cfg: Model3Config | None = None) -> RiskResult:
    """Backward-compatible alias."""
    return run_validation_benchmark(cfg)


def _score_column_for_table(table_name: str, cfg: Model3Config) -> str:
    if table_name.startswith("model2_nodes"):
        return cfg.model2_node_score_column
    if table_name.startswith("model2_edges"):
        return cfg.model2_edge_score_column
    return cfg.model1_score_column


def _num_edge_rows(tables: dict) -> int:
    return sum(len(table) for name, table in tables.items() if "_edges" in name)


def _warnings(metrics: dict) -> list[str]:
    warnings: list[str] = []
    for name, payload in metrics.items():
        if payload["num_reference_positive"] == 0:
            warnings.append(f"{name}: no positive reference labels")
        if payload["roc_auc"] is None:
            warnings.append(f"{name}: ROC-AUC unavailable because reference labels contain one class")
    return warnings

