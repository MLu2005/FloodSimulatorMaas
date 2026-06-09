from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely import wkb

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from flood_evac.risk_models.model3_validation_benchmark.metrics import validation_metric_bundle

DEFAULT_JRC_DEPTHS = ROOT / "data/models/model1_jrc_glofas_scenarios/edge_depths_by_rp.parquet"
DEFAULT_LIWO_METADATA = ROOT / "data/reference/liwo/metadata.json"
DEFAULT_LIWO_TILE_DIR = ROOT / "data/reference/liwo/tiles"
DEFAULT_EDGES = ROOT / "data/core/edges.parquet"
DEFAULT_MODEL1_EDGES = ROOT / "data/models/model1_static_susceptibility/edges_static_susceptibility.parquet"
DEFAULT_OUTPUT_DIR = ROOT / "data/reference/flood_validation"
DEFAULT_NETWORK_CRS = "EPSG:32631"
DEFAULT_SAMPLE_INTERVAL_M = 10.0


def load_network_edges(path: Path, source_crs: str) -> gpd.GeoDataFrame:
    edges_df = pd.read_parquet(path)
    if "edge_id" not in edges_df.columns or "geometry" not in edges_df.columns:
        raise ValueError(f"{path} must contain edge_id and geometry columns")
    geometries = edges_df["geometry"].apply(lambda value: wkb.loads(value) if isinstance(value, bytes) else value)
    return gpd.GeoDataFrame(edges_df.drop(columns=["geometry"]), geometry=geometries, crs=source_crs)


def sample_points_along_line(geom, interval_m: float) -> list[tuple[float, float]]:
    if geom is None or geom.is_empty:
        return []
    length = float(geom.length)
    if length <= 0:
        point = geom.centroid
        return [(float(point.x), float(point.y))]
    distances = np.arange(0.0, length + interval_m, interval_m)
    if distances[-1] < length:
        distances = np.append(distances, length)
    points = [geom.interpolate(float(min(distance, length))) for distance in distances]
    return [(float(point.x), float(point.y)) for point in points]


def max_depth_by_edge(raster_path: Path, edges: gpd.GeoDataFrame, sample_interval_m: float) -> pd.Series:
    values: list[float] = []
    with rasterio.open(raster_path) as src:
        raster_edges = edges.to_crs(src.crs)
        for geom in raster_edges.geometry:
            points = sample_points_along_line(geom, sample_interval_m)
            if not points:
                values.append(0.0)
                continue
            samples = np.array([sample[0] for sample in src.sample(points, masked=True)], dtype=np.float32)
            samples = samples[np.isfinite(samples)]
            samples = samples[samples > 0]
            values.append(float(samples.max()) if samples.size else 0.0)
    return pd.Series(values, index=edges.index, dtype=float)


def build_jrc_labels(jrc_depths_path: Path) -> pd.DataFrame:
    depths = pd.read_parquet(jrc_depths_path)
    required = {"rp", "edge_id", "max_depth_m"}
    missing = required - set(depths.columns)
    if missing:
        raise ValueError(f"{jrc_depths_path} is missing columns: {sorted(missing)}")
    out = depths[["rp", "edge_id", "max_depth_m"]].copy()
    out = out.rename(columns={"rp": "ref_scenario", "max_depth_m": "ref_depth"})
    out.insert(0, "ref_family", "jrc_glofas")
    out["ref_source"] = "JRC/GloFAS"
    out["ref_flood"] = (out["ref_depth"].astype(float) > 0.0).astype(int)
    return out[["ref_family", "ref_source", "ref_scenario", "edge_id", "ref_depth", "ref_flood"]]


def load_liwo_layers(metadata_path: Path, tile_dir: Path) -> list[dict[str, object]]:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    layers = []
    for item in metadata["layers"]:
        layer_name = str(item["layer"])
        scenario = layer_name.replace("MaximaleWaterdiepteNederland_", "")
        layers.append(
            {
                "ref_scenario": scenario,
                "ref_source": "LIWO / Basisinformatie Overstromingen",
                "probability_class": item["probability_class_nl"],
                "approx_return_period_years": item["approx_return_period_years"],
                "path": tile_dir / Path(item["file"]).name,
            }
        )
    return layers


def build_liwo_labels(
    metadata_path: Path,
    tile_dir: Path,
    edges: gpd.GeoDataFrame,
    sample_interval_m: float,
) -> pd.DataFrame:
    rows = []
    for layer in load_liwo_layers(metadata_path, tile_dir):
        raster_path = Path(layer["path"])
        if not raster_path.exists():
            raise FileNotFoundError(raster_path)
        depths = max_depth_by_edge(raster_path, edges, sample_interval_m)
        frame = pd.DataFrame(
            {
                "ref_family": "liwo",
                "ref_source": layer["ref_source"],
                "ref_scenario": layer["ref_scenario"],
                "probability_class": layer["probability_class"],
                "approx_return_period_years": layer["approx_return_period_years"],
                "edge_id": edges["edge_id"].astype(int).to_numpy(),
                "ref_depth": depths.to_numpy(dtype=float),
            }
        )
        frame["ref_flood"] = (frame["ref_depth"] > 0.0).astype(int)
        rows.append(frame)
    return pd.concat(rows, ignore_index=True)


def write_table(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".csv":
        df.to_csv(path, index=False)
    else:
        df.to_parquet(path, index=False)


def summarize_labels(labels: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (family, scenario), group in labels.groupby(["ref_family", "ref_scenario"], sort=True):
        depth = group["ref_depth"].astype(float)
        positive = depth[depth > 0.0]
        rows.append(
            {
                "ref_family": family,
                "ref_scenario": scenario,
                "edges": int(len(group)),
                "ref_flood_positive": int(group["ref_flood"].astype(int).sum()),
                "ref_flood_share": float(group["ref_flood"].astype(int).mean()),
                "max_ref_depth_m": float(depth.max()) if len(depth) else 0.0,
                "p95_positive_ref_depth_m": float(positive.quantile(0.95)) if len(positive) else 0.0,
            }
        )
    return pd.DataFrame(rows)


def compute_model1_metrics(
    labels: pd.DataFrame,
    model1_edges_path: Path,
    threshold: float,
    top_k_fractions: tuple[float, ...],
) -> tuple[pd.DataFrame, dict]:
    model1 = pd.read_parquet(model1_edges_path)
    if "edge_id" not in model1.columns or "susceptibility_score" not in model1.columns:
        raise ValueError(f"{model1_edges_path} must contain edge_id and susceptibility_score")
    scores = model1[["edge_id", "susceptibility_score"]].copy()
    rows = []
    details: dict[str, dict] = {}
    for (family, scenario), group in labels.groupby(["ref_family", "ref_scenario"], sort=True):
        merged = scores.merge(group[["edge_id", "ref_depth", "ref_flood"]], on="edge_id", how="inner")
        metrics = validation_metric_bundle(
            merged,
            score_column="susceptibility_score",
            label_column="ref_flood",
            threshold=threshold,
            top_k_fractions=top_k_fractions,
            depth_column="ref_depth",
        )
        key = f"{family}__{scenario}"
        details[key] = metrics
        rows.append(
            {
                "ref_family": family,
                "ref_scenario": scenario,
                "n": metrics["n"],
                "num_reference_positive": metrics["num_reference_positive"],
                "roc_auc": metrics["roc_auc"],
                "spearman_score_vs_depth": metrics.get("spearman_score_vs_depth"),
                "top_5_percent_positive_capture": metrics["top_k_overlap"]["top_5_percent"]["positive_capture"],
                "top_10_percent_positive_capture": metrics["top_k_overlap"]["top_10_percent"]["positive_capture"],
                "top_20_percent_positive_capture": metrics["top_k_overlap"]["top_20_percent"]["positive_capture"],
            }
        )
    return pd.DataFrame(rows), details


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Build binary flood-impact edge reference labels for JRC/GloFAS and LIWO."
    )
    parser.add_argument("--jrc-depths", type=Path, default=DEFAULT_JRC_DEPTHS)
    parser.add_argument("--liwo-metadata", type=Path, default=DEFAULT_LIWO_METADATA)
    parser.add_argument("--liwo-tile-dir", type=Path, default=DEFAULT_LIWO_TILE_DIR)
    parser.add_argument("--edges", type=Path, default=DEFAULT_EDGES)
    parser.add_argument("--network-crs", default=DEFAULT_NETWORK_CRS)
    parser.add_argument("--model1-edges", type=Path, default=DEFAULT_MODEL1_EDGES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--sample-interval-m", type=float, default=DEFAULT_SAMPLE_INTERVAL_M)
    parser.add_argument("--classification-threshold", type=float, default=0.5)
    args = parser.parse_args()

    edges = load_network_edges(args.edges, args.network_crs)
    jrc = build_jrc_labels(args.jrc_depths)
    liwo = build_liwo_labels(args.liwo_metadata, args.liwo_tile_dir, edges, args.sample_interval_m)
    all_labels = pd.concat([jrc, liwo], ignore_index=True, sort=False)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "jrc": args.output_dir / "jrc_glofas_edge_flood_labels",
        "liwo": args.output_dir / "liwo_edge_flood_labels",
        "all": args.output_dir / "all_edge_flood_labels",
    }
    for name, base in outputs.items():
        table = {"jrc": jrc, "liwo": liwo, "all": all_labels}[name]
        write_table(table, base.with_suffix(".parquet"))
        write_table(table, base.with_suffix(".csv"))

    summary = summarize_labels(all_labels)
    write_table(summary, args.output_dir / "edge_flood_label_summary.csv")

    if args.model1_edges.exists():
        metric_table, metric_details = compute_model1_metrics(
            all_labels,
            args.model1_edges,
            threshold=args.classification_threshold,
            top_k_fractions=(0.05, 0.10, 0.20),
        )
        write_table(metric_table, args.output_dir / "model1_susceptibility_roc_auc_by_reference.csv")
        (args.output_dir / "model1_susceptibility_metrics.json").write_text(
            json.dumps(metric_details, indent=2),
            encoding="utf-8",
        )
    else:
        print(f"Model 1 edge scores not found at {args.model1_edges}; wrote labels only.")

    print(f"Wrote flood reference labels to {args.output_dir}")


if __name__ == "__main__":
    main()
