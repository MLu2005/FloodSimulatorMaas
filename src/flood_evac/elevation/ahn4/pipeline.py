# Co-authored-by: lars <lars.van.dijnen@gmail.com>
"""
Main entry point for smashing AHN4 elevation data into our road network

This script orchestrates the whole pipeline: fetching the PDOK index, downloading 
the needed tiles based on our bounding box, sampling the rasters, and bolting the z-values 
onto our node and edge parquet files
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

from flood_evac.elevation.ahn4.augment import (
    TARGET_CRS,
    augment_nodes_and_edges,
    compute_aoi_bounds_28992,
    filter_tiles_for_aoi,
    load_graph_data,
)
from flood_evac.elevation.ahn4.pdok import download_tile_if_needed, fetch_and_parse_dtm_catalog


# writer: Omar
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Augment road graph with AHN4 DTM elevations from PDOK ATOM "
            "(node z, edge z_mean/z_min/z_max/slope)."
        )
    )
    parser.add_argument("--nodes", default="data/core/nodes.parquet")
    parser.add_argument("--edges", default="data/core/edges.parquet")
    parser.add_argument(
        "--source-crs",
        default=None,
        help="Override source CRS for nodes/edges (e.g. EPSG:32631 or EPSG:4326)",
    )
    parser.add_argument("--sample-step-m", type=float, default=5.0)
    parser.add_argument(
        "--fallback-radii-m",
        default="1.0,2.0,5.0,10.0,20.0",
        help="Comma-separated fallback radii in meters for nodata sampling",
    )
    parser.add_argument(
        "--max-fallback-window-px",
        type=int,
        default=20,
        help="Maximum raster-window radius in pixels for nearest-valid fallback",
    )
    parser.add_argument("--ahn-root", default="data/dtm/ahn4")
    parser.add_argument("--out-dir", default="data/dtm/ahn4/output")
    parser.add_argument(
        "--export-gpkg",
        action="store_true",
        help="Also export GeoPackage with node/edge layers",
    )
    return parser.parse_args()


# writer: Omar
def run_pipeline(args: argparse.Namespace) -> dict[str, object]:
    project_root = Path(__file__).resolve().parents[3]
    nodes_path = (project_root / args.nodes).resolve()
    edges_path = (project_root / args.edges).resolve()
    ahn_root = (project_root / args.ahn_root).resolve()
    out_dir = (project_root / args.out_dir).resolve()
    index_dir = ahn_root / "index"
    tiles_dir = ahn_root / "tiles"
    out_dir.mkdir(parents=True, exist_ok=True)

    fallback_radii_m = [float(x.strip()) for x in args.fallback_radii_m.split(",") if x.strip()]

    print(f"[INFO] nodes path: {nodes_path}")
    print(f"[INFO] edges path: {edges_path}")
    graph = load_graph_data(nodes_path, edges_path, source_crs=args.source_crs)

    print("[INFO] Fetching and parsing PDOK AHN4 DTM ATOM feed...")
    tile_catalog = fetch_and_parse_dtm_catalog(index_dir=index_dir)
    print(f"[INFO] DTM tile catalog size: {len(tile_catalog)}")

    aoi_bounds = compute_aoi_bounds_28992(graph)
    selected_tiles = filter_tiles_for_aoi(tile_catalog, aoi_bounds_28992=aoi_bounds)
    if not selected_tiles:
        raise RuntimeError("No AHN tiles intersect AOI")
    print(f"[INFO] AOI ({TARGET_CRS}): {aoi_bounds}")
    print(f"[INFO] Intersecting tiles: {len(selected_tiles)}")

    tile_paths: list[Path] = []
    downloaded = 0
    for tile in selected_tiles:
        path, did_download = download_tile_if_needed(tile, tiles_dir=tiles_dir)
        tile_paths.append(path)
        if did_download:
            downloaded += 1
    print(f"[INFO] Downloaded tiles this run: {downloaded}")

    print("[INFO] Sampling AHN elevations for nodes and edges...")
    nodes_aug, edges_aug, report = augment_nodes_and_edges(
        graph=graph,
        tile_paths=tile_paths,
        sample_step_m=float(args.sample_step_m),
        fallback_radii_m=fallback_radii_m,
        max_window_px=int(args.max_fallback_window_px),
    )

    nodes_out = out_dir / "nodes_with_ahn.parquet"
    edges_out = out_dir / "edges_with_ahn.parquet"
    nodes_aug.to_parquet(nodes_out, index=False)
    edges_aug.to_parquet(edges_out, index=False)

    nodes_csv = out_dir / "nodes_with_ahn.csv"
    edges_csv = out_dir / "edges_with_ahn.csv"
    nodes_aug[["node_id", "x", "y", "z"]].to_csv(nodes_csv, index=False)
    edges_aug[["edge_id", "u", "v", "length", "z_mean", "z_min", "z_max", "slope"]].to_csv(
        edges_csv, index=False
    )

    gpkg_path = out_dir / "ahn4_augmented.gpkg"
    if args.export_gpkg:
        nodes_gdf = gpd.GeoDataFrame(
            nodes_aug.copy(),
            geometry=gpd.points_from_xy(nodes_aug["x"], nodes_aug["y"], crs=TARGET_CRS),
            crs=TARGET_CRS,
        )
        edges_gdf = graph.edges_28992.copy()
        edges_gdf = edges_gdf.drop(columns=[c for c in ["z_mean", "z_min", "z_max", "slope"] if c in edges_gdf.columns])
        edges_gdf = edges_gdf.merge(
            edges_aug[["edge_id", "z_mean", "z_min", "z_max", "slope"]],
            on="edge_id",
            how="left",
        )
        nodes_gdf.to_file(gpkg_path, layer="nodes_with_ahn", driver="GPKG")
        edges_gdf.to_file(gpkg_path, layer="edges_with_ahn", driver="GPKG")

    # Visualization outputs for human inspection.
    viz_dir = out_dir / "viz"
    viz_dir.mkdir(parents=True, exist_ok=True)

    nodes_plot = gpd.GeoDataFrame(
        nodes_aug[["node_id", "z"]].copy(),
        geometry=graph.nodes_28992.geometry,
        crs=TARGET_CRS,
    )
    edges_plot = graph.edges_28992[["edge_id", "geometry"]].copy()
    edges_plot = edges_plot.merge(
        edges_aug[["edge_id", "z_mean", "z_min", "z_max", "slope"]],
        on="edge_id",
        how="left",
    )

    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot[edges_plot["z_mean"].isna()].plot(ax=ax, color="lightgray", linewidth=0.6, alpha=0.8)
    edges_plot[edges_plot["z_mean"].notna()].plot(
        ax=ax, column="z_mean", cmap="terrain", linewidth=0.8, legend=True
    )
    ax.set_title("AHN4 DTM Edge Mean Elevation (z_mean)")
    ax.set_axis_off()
    fig.savefig(viz_dir / "edge_z_mean_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot.plot(ax=ax, color="#2b2b2b", linewidth=0.2, alpha=0.2)
    nodes_plot[nodes_plot["z"].isna()].plot(ax=ax, color="red", markersize=5, alpha=0.7, label="missing z")
    nodes_plot[nodes_plot["z"].notna()].plot(
        ax=ax, column="z", cmap="viridis", markersize=7, legend=True, alpha=0.8
    )
    ax.set_title("AHN4 DTM Node Elevation (z)")
    ax.set_axis_off()
    fig.savefig(viz_dir / "node_z_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    vals = edges_aug["z_mean"].dropna().to_numpy()
    if len(vals) > 0:
        ax.hist(vals, bins=50, color="#2f6db0", alpha=0.85, edgecolor="white")
    ax.set_title("Distribution of Edge Mean Elevation (z_mean)")
    ax.set_xlabel("Elevation (m NAP)")
    ax.set_ylabel("Edge count")
    fig.savefig(viz_dir / "edge_z_mean_hist.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    report.update(
        {
            "aoi_bounds_28992": aoi_bounds,
            "intersecting_tiles_count": int(len(selected_tiles)),
            "downloaded_tiles_count": int(downloaded),
            "selected_tiles": [asdict(tile) for tile in selected_tiles],
            "output_nodes_parquet": str(nodes_out),
            "output_edges_parquet": str(edges_out),
            "output_nodes_csv": str(nodes_csv),
            "output_edges_csv": str(edges_csv),
            "output_gpkg": str(gpkg_path) if args.export_gpkg else None,
            "visualizations": [
                str(viz_dir / "edge_z_mean_map.png"),
                str(viz_dir / "node_z_map.png"),
                str(viz_dir / "edge_z_mean_hist.png"),
            ],
        }
    )

    report_path = out_dir / "validation_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[OK] Saved nodes with AHN to: {nodes_out}")
    print(f"[OK] Saved edges with AHN to: {edges_out}")
    print(f"[OK] Validation report: {report_path}")
    print("[INFO] Sample nodes:")
    print(nodes_aug[["node_id", "x", "y", "z"]].head(5).to_string(index=False))
    print("[INFO] Sample edges:")
    print(edges_aug[["edge_id", "u", "v", "length", "z_mean", "z_min", "z_max", "slope"]].head(5).to_string(index=False))

    return report


# writer: Omar
def main() -> None:
    args = parse_args()
    run_pipeline(args)


if __name__ == "__main__":
    main()
