from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.base.classification import classify_scores
from flood_evac.risk_models.base.diagnostics import score_distribution, summarize_scores, top_n_records
from flood_evac.risk_models.base.io import write_json, write_scores
from flood_evac.risk_models.base.metadata import build_run_metadata, hash_config
from flood_evac.risk_models.base.types import RiskResult
from flood_evac.risk_models.model1_static_susceptibility.config import Model1Config
from flood_evac.risk_models.model1_static_susceptibility.features import (
    ablation_sensitivity,
    apply_weighted_score,
    engineer_edge_features,
    engineer_node_features,
)
from flood_evac.risk_models.model1_static_susceptibility.io import load_inputs, validate_inputs

LOGGER = logging.getLogger(__name__)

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


def _dedupe_keep_order(columns: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for col in columns:
        if col in seen:
            continue
        seen.add(col)
        out.append(col)
    return out


def _select_node_output_columns(nodes: pd.DataFrame) -> list[str]:
    preferred = [
        "node_id",
        "x",
        "y",
        "geometry",
        "z",
        "z_source",
        "elevation_raw",
        "local_neighborhood_median_z",
        "local_relative_lowness",
        "local_elevation_percentile",
        "distance_to_water",
        "water_connectivity_flag",
        "nearest_water_type",
        "slope_proxy",
        "depression_fraction_higher_neighbors",
        "depression_delta_from_median",
        "depression_proxy",
        "depression_flag",
        "neighborhood_low_elevation_density",
    ]
    preferred += NODE_SCORE_FEATURES
    preferred += [f"contrib_{f}" for f in NODE_SCORE_FEATURES]
    preferred += [
        "susceptibility_score",
        "susceptibility_class",
        "model_name",
        "model_version",
        "config_hash",
    ]
    return [c for c in _dedupe_keep_order(preferred) if c in nodes.columns]


def _select_edge_output_columns(edges: pd.DataFrame) -> list[str]:
    preferred = [
        "edge_id",
        "u",
        "v",
        "source",
        "target",
        "geometry",
        "z_mean",
        "z_min",
        "z_max",
        "slope",
        "distance_to_water_edge",
        "endpoint_susceptibility_mean",
        "endpoint_susceptibility_max",
        "low_clearance_proxy",
    ]
    preferred += EDGE_SCORE_FEATURES
    preferred += [f"contrib_{f}" for f in EDGE_SCORE_FEATURES]
    preferred += [
        "susceptibility_score",
        "susceptibility_class",
        "model_name",
        "model_version",
        "config_hash",
    ]
    return [c for c in _dedupe_keep_order(preferred) if c in edges.columns]


def _feature_summary(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    cfg: Model1Config,
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for feat in NODE_SCORE_FEATURES:
        rows.append(
            {
                "level": "node",
                "feature": feat,
                "weight": cfg.node_weights[feat],
                "mean_feature_value": float(nodes[feat].mean()),
                "mean_contribution": float(nodes[f"contrib_{feat}"].mean()),
            }
        )
    for feat in EDGE_SCORE_FEATURES:
        rows.append(
            {
                "level": "edge",
                "feature": feat,
                "weight": cfg.edge_weights[feat],
                "mean_feature_value": float(edges[feat].mean()),
                "mean_contribution": float(edges[f"contrib_{feat}"].mean()),
            }
        )
    return pd.DataFrame(rows)


def _export_geojson_if_enabled(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    out_dir: Path,
    cfg: Model1Config,
) -> list[str]:
    if not cfg.export_geojson:
        return []
    try:
        from shapely.geometry import Point, mapping
        from flood_evac.risk_models.base.spatial import parse_geometry_series
    except Exception:
        LOGGER.warning("Skipping GeoJSON export because shapely is unavailable.")
        return []

    files: list[str] = []
    node_geojson = out_dir / "nodes_static_susceptibility.geojson"
    edge_geojson = out_dir / "edges_static_susceptibility.geojson"

    node_features = []
    if {"x", "y"}.issubset(nodes.columns):
        geoms = [Point(float(x), float(y)) for x, y in zip(nodes["x"], nodes["y"])]
    elif "geometry" in nodes.columns:
        geoms = parse_geometry_series(nodes["geometry"])
    else:
        geoms = [None] * len(nodes)
    for geom, (_, row) in zip(geoms, nodes.iterrows()):
        if geom is None:
            continue
        node_features.append(
            {
                "type": "Feature",
                "geometry": mapping(geom),
                "properties": {
                    "node_id": int(row["node_id"]),
                    "susceptibility_score": float(row["susceptibility_score"]),
                    "susceptibility_class": str(row["susceptibility_class"]),
                },
            }
        )
    write_json({"type": "FeatureCollection", "features": node_features}, node_geojson)
    files.append(str(node_geojson))

    edge_features = []
    if "geometry" in edges.columns:
        geoms = parse_geometry_series(edges["geometry"])
    else:
        geoms = [None] * len(edges)
    for geom, (_, row) in zip(geoms, edges.iterrows()):
        if geom is None:
            continue
        edge_features.append(
            {
                "type": "Feature",
                "geometry": mapping(geom),
                "properties": {
                    "edge_id": int(row["edge_id"]),
                    "susceptibility_score": float(row["susceptibility_score"]),
                    "susceptibility_class": str(row["susceptibility_class"]),
                },
            }
        )
    write_json({"type": "FeatureCollection", "features": edge_features}, edge_geojson)
    files.append(str(edge_geojson))
    return files


def run_static_susceptibility(cfg: Model1Config | None = None) -> RiskResult:
    cfg = cfg or Model1Config()
    cfg.validate()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    loaded = load_inputs(cfg)
    validate_inputs(loaded.nodes, loaded.edges, loaded.water)
    LOGGER.info("Loaded inputs: nodes=%s edges=%s water=%s", len(loaded.nodes), len(loaded.edges), len(loaded.water))

    nodes_feat, node_meta = engineer_node_features(loaded.nodes, loaded.edges, loaded.water, cfg)
    nodes_scored = apply_weighted_score(nodes_feat, NODE_SCORE_FEATURES, cfg.node_weights)
    nodes_scored["susceptibility_class"] = classify_scores(
        nodes_scored["susceptibility_score"],
        method=cfg.classification_method,
        fixed_thresholds=cfg.classification_fixed_thresholds,
    )

    edges_feat = engineer_edge_features(loaded.edges, nodes_scored, loaded.water, cfg)
    edges_scored = apply_weighted_score(edges_feat, EDGE_SCORE_FEATURES, cfg.edge_weights)
    edges_scored["susceptibility_class"] = classify_scores(
        edges_scored["susceptibility_score"],
        method=cfg.classification_method,
        fixed_thresholds=cfg.classification_fixed_thresholds,
    )

    config_hash = hash_config(cfg.to_dict())
    for df in (nodes_scored, edges_scored):
        df["model_name"] = cfg.model_name
        df["model_version"] = cfg.model_version
        df["config_hash"] = config_hash

    out_dir = Path(cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    nodes_path = write_scores(nodes_scored[_select_node_output_columns(nodes_scored)], out_dir / "nodes_static_susceptibility.parquet")
    edges_path = write_scores(edges_scored[_select_edge_output_columns(edges_scored)], out_dir / "edges_static_susceptibility.parquet")
    feature_summary = _feature_summary(nodes_scored, edges_scored, cfg)
    feature_summary_path = out_dir / "feature_summary.csv"
    feature_summary.to_csv(feature_summary_path, index=False)

    diagnostics = {
        "model_name": cfg.model_name,
        "model_version": cfg.model_version,
        "counts": {
            "nodes": int(len(nodes_scored)),
            "edges": int(len(edges_scored)),
        },
        "null_checks": {
            "node_score_nulls": int(nodes_scored["susceptibility_score"].isna().sum()),
            "edge_score_nulls": int(edges_scored["susceptibility_score"].isna().sum()),
            "node_distance_to_water_nulls": int(nodes_scored["distance_to_water"].isna().sum()),
            "edge_distance_to_water_nulls": int(edges_scored["distance_to_water_edge"].isna().sum()),
        },
        "node_score_distribution": score_distribution(nodes_scored["susceptibility_score"]),
        "edge_score_distribution": score_distribution(edges_scored["susceptibility_score"]),
        "node_class_distribution": summarize_scores(nodes_scored["susceptibility_class"]),
        "edge_class_distribution": summarize_scores(edges_scored["susceptibility_class"]),
        "top20_nodes": top_n_records(nodes_scored, "node_id", "susceptibility_score", "susceptibility_class", n=20),
        "top20_edges": top_n_records(edges_scored, "edge_id", "susceptibility_score", "susceptibility_class", n=20),
        "node_ablation_sensitivity": ablation_sensitivity(nodes_scored, NODE_SCORE_FEATURES, cfg.node_weights),
        "edge_ablation_sensitivity": ablation_sensitivity(edges_scored, EDGE_SCORE_FEATURES, cfg.edge_weights),
        "named_water_features_check": {
            "maas_present": bool((loaded.water.get("name", pd.Series(dtype=str)).astype(str).str.contains("Maas", case=False, na=False)).any()),
            "canal_de_lanaye_present": bool((loaded.water.get("name", pd.Series(dtype=str)).astype(str).str.contains("Canal de Lanaye", case=False, na=False)).any()),
        },
    }
    diagnostics_path = write_json(diagnostics, out_dir / "diagnostics.json")

    metadata = build_run_metadata(cfg.model_name)
    metadata.update(
        {
            "model_version": cfg.model_version,
            "config_hash": config_hash,
            "config": cfg.to_dict(),
            "input_paths": {
                "nodes": str(loaded.nodes_path),
                "edges": str(loaded.edges_path),
                "water": str(loaded.water_path),
            },
            "output_paths": {
                "nodes": str(nodes_path),
                "edges": str(edges_path),
                "diagnostics": str(diagnostics_path),
                "feature_summary": str(feature_summary_path),
            },
            "neighborhood_mode_used": node_meta["neighborhood_mode_used"],
            "crs": "unknown",
        }
    )
    metadata_path = write_json(metadata, out_dir / "metadata.json")

    geojson_files = _export_geojson_if_enabled(nodes_scored, edges_scored, out_dir, cfg)
    if geojson_files:
        metadata["output_paths"]["geojson"] = geojson_files
        write_json(metadata, metadata_path)

    LOGGER.info("Model 1 complete: nodes=%s edges=%s output_dir=%s", len(nodes_scored), len(edges_scored), out_dir)

    return RiskResult(
        model_name=cfg.model_name,
        num_edges=int(len(edges_scored)),
        output_path=str(out_dir),
    )


def run_model(cfg: Model1Config | None = None) -> RiskResult:
    """Backward-compatible alias."""
    return run_static_susceptibility(cfg)
