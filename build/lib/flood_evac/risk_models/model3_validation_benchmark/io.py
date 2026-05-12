from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.base.io import read_edges, read_nodes, require_columns, resolve_existing_path, write_json, write_scores
from flood_evac.risk_models.model3_validation_benchmark.config import Model3Config


@dataclass(frozen=True)
class LoadedInputs:
    model1_nodes: pd.DataFrame | None
    model1_edges: pd.DataFrame | None
    model2_nodes: pd.DataFrame | None
    model2_edges: pd.DataFrame | None
    reference_nodes: pd.DataFrame
    reference_edges: pd.DataFrame | None
    paths: dict[str, str | None]


def load_inputs(cfg: Model3Config) -> LoadedInputs:
    model1_nodes_path = _resolve_optional_path(cfg.model1_nodes_input_candidates)
    model1_edges_path = _resolve_optional_path(cfg.model1_edges_input_candidates)
    model2_nodes_path = _resolve_optional_path(cfg.model2_nodes_input_candidates)
    model2_edges_path = _resolve_optional_path(cfg.model2_edges_input_candidates)
    reference_nodes_path = resolve_existing_path(cfg.reference_nodes_input_candidates)
    reference_edges_path = _resolve_optional_path(cfg.reference_edges_input_candidates)

    if cfg.require_model1 and (model1_nodes_path is None or model1_edges_path is None):
        raise FileNotFoundError("Model 1 node/edge outputs are required but were not found")
    if cfg.require_model2 and model2_nodes_path is None:
        raise FileNotFoundError("Model 2 node outputs are required but were not found")
    if cfg.require_edges and reference_edges_path is None:
        raise FileNotFoundError("Reference edge labels are required but were not found")

    return LoadedInputs(
        model1_nodes=read_nodes(model1_nodes_path) if model1_nodes_path else None,
        model1_edges=read_edges(model1_edges_path) if model1_edges_path else None,
        model2_nodes=read_nodes(model2_nodes_path) if model2_nodes_path else None,
        model2_edges=read_edges(model2_edges_path) if model2_edges_path else None,
        reference_nodes=_read_table(reference_nodes_path),
        reference_edges=_read_table(reference_edges_path) if reference_edges_path else None,
        paths={
            "model1_nodes": str(model1_nodes_path) if model1_nodes_path else None,
            "model1_edges": str(model1_edges_path) if model1_edges_path else None,
            "model2_nodes": str(model2_nodes_path) if model2_nodes_path else None,
            "model2_edges": str(model2_edges_path) if model2_edges_path else None,
            "reference_nodes": str(reference_nodes_path),
            "reference_edges": str(reference_edges_path) if reference_edges_path else None,
        },
    )


def validate_inputs(loaded: LoadedInputs, cfg: Model3Config) -> None:
    require_columns(loaded.reference_nodes, ["node_id", cfg.reference_label_column], "reference_nodes")
    _validate_reference_labels(loaded.reference_nodes, cfg.reference_label_column, "reference_nodes")
    if loaded.reference_edges is not None:
        require_columns(loaded.reference_edges, ["edge_id", cfg.reference_label_column], "reference_edges")
        _validate_reference_labels(loaded.reference_edges, cfg.reference_label_column, "reference_edges")

    if loaded.model1_nodes is not None:
        require_columns(loaded.model1_nodes, ["node_id", cfg.model1_score_column], "model1_nodes")
    if loaded.model1_edges is not None:
        require_columns(loaded.model1_edges, ["edge_id", cfg.model1_score_column], "model1_edges")
    if loaded.model2_nodes is not None:
        require_columns(
            loaded.model2_nodes,
            ["node_id", cfg.model2_scenario_column, cfg.model2_node_score_column],
            "model2_nodes",
        )
    if loaded.model2_edges is not None:
        require_columns(
            loaded.model2_edges,
            ["edge_id", cfg.model2_scenario_column, cfg.model2_edge_score_column],
            "model2_edges",
        )


def build_validation_tables(loaded: LoadedInputs, cfg: Model3Config) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {}
    ref_nodes = loaded.reference_nodes.copy()
    ref_edges = loaded.reference_edges.copy() if loaded.reference_edges is not None else None

    if loaded.model1_nodes is not None:
        tables["model1_nodes"] = _merge_reference(
            loaded.model1_nodes,
            ref_nodes,
            key="node_id",
            score_col=cfg.model1_score_column,
            label_col=cfg.reference_label_column,
            depth_col=cfg.reference_depth_column,
        )
    if loaded.model1_edges is not None and ref_edges is not None:
        tables["model1_edges"] = _merge_reference(
            loaded.model1_edges,
            ref_edges,
            key="edge_id",
            score_col=cfg.model1_score_column,
            label_col=cfg.reference_label_column,
            depth_col=cfg.reference_depth_column,
        )
    if loaded.model2_nodes is not None:
        for scenario_name, group in loaded.model2_nodes.groupby(cfg.model2_scenario_column, dropna=False):
            scenario_key = _safe_name(str(scenario_name))
            tables[f"model2_nodes__{scenario_key}"] = _merge_reference(
                group,
                ref_nodes,
                key="node_id",
                score_col=cfg.model2_node_score_column,
                label_col=cfg.reference_label_column,
                depth_col=cfg.reference_depth_column,
            )
    if loaded.model2_edges is not None and ref_edges is not None:
        for scenario_name, group in loaded.model2_edges.groupby(cfg.model2_scenario_column, dropna=False):
            scenario_key = _safe_name(str(scenario_name))
            tables[f"model2_edges__{scenario_key}"] = _merge_reference(
                group,
                ref_edges,
                key="edge_id",
                score_col=cfg.model2_edge_score_column,
                label_col=cfg.reference_label_column,
                depth_col=cfg.reference_depth_column,
            )
    return tables


def write_outputs(tables: dict[str, pd.DataFrame], metrics: dict, diagnostics: dict, metadata: dict, cfg: Model3Config) -> dict[str, str]:
    out_dir = Path(cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    paths: dict[str, str] = {}
    for name, table in tables.items():
        paths[f"table_{name}"] = str(write_scores(table, out_dir / f"{name}_validation_table.parquet"))
    paths["metrics"] = str(write_json(metrics, out_dir / "validation_metrics.json"))
    paths["diagnostics"] = str(write_json(diagnostics, out_dir / "diagnostics.json"))
    metadata["output_paths"] = paths.copy()
    paths["metadata"] = str(write_json(metadata, out_dir / "metadata.json"))
    return paths


def _resolve_optional_path(candidates: tuple[str, ...]) -> Path | None:
    for candidate in candidates:
        p = Path(candidate)
        if p.exists():
            return p
    return None


def _read_table(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    if p.suffix.lower() == ".csv":
        return pd.read_csv(p)
    return pd.read_parquet(p)


def _validate_reference_labels(df: pd.DataFrame, label_col: str, dataset_name: str) -> None:
    labels = set(df[label_col].dropna().astype(int).unique().tolist())
    if not labels.issubset({0, 1}):
        raise ValueError(f"{dataset_name}.{label_col} must contain binary 0/1 labels")


def _merge_reference(
    model_df: pd.DataFrame,
    reference_df: pd.DataFrame,
    key: str,
    score_col: str,
    label_col: str,
    depth_col: str,
) -> pd.DataFrame:
    ref_cols = [key, label_col]
    if depth_col in reference_df.columns:
        ref_cols.append(depth_col)
    merged = model_df.merge(reference_df[ref_cols], on=key, how="inner")
    if merged.empty:
        raise ValueError(f"No overlapping {key} values between model output and reference labels")
    merged[score_col] = merged[score_col].astype(float).clip(0.0, 1.0)
    merged[label_col] = merged[label_col].astype(int)
    return merged


def _safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in value)

