from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
import pandas as pd

from flood_evac.elevation.ahn4.augment import (
    TARGET_CRS,
    compute_aoi_bounds_28992,
    load_graph_data,
)
from flood_evac.elevation.belgium import (
    download_belgium_manifest,
    download_belgium_official_sources_for_aoi,
    prepare_belgium_sources,
)
from flood_evac.elevation.diagnostics import make_source_validation_plot
from flood_evac.elevation.dutch import prepare_ahn_sources
from flood_evac.elevation.merge import build_merged_terrain, open_merged_datasets
from flood_evac.elevation.sampling import sample_graph_from_merged_raster
from flood_evac.elevation.types import RasterSource


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build merged elevation (AHN + Belgium DTM/MNT) and sample graph elevations."
    )
    parser.add_argument("--nodes", default="data/core/nodes.parquet")
    parser.add_argument("--edges", default="data/core/edges.parquet")
    parser.add_argument("--source-crs", default=None)
    parser.add_argument("--sample-step-m", type=float, default=5.0)
    parser.add_argument("--fallback-radii-m", default="1.0,2.0,5.0,10.0,20.0")
    parser.add_argument("--max-fallback-window-px", type=int, default=20)
    parser.add_argument("--ahn-root", default="data/dtm/ahn4")
    parser.add_argument("--belgium-root", default="data/dtm/belgium")
    parser.add_argument("--belgium-manifest", default=None, help="Optional JSON manifest of Belgian raster URLs")
    parser.add_argument(
        "--download-belgium-from-manifest",
        action="store_true",
        help="Download Belgium rasters from manifest before selection",
    )
    parser.add_argument(
        "--download-belgium-official",
        action="store_true",
        help="Download official Belgian terrain chunks for AOI (currently Flanders WCS auto-wired)",
    )
    parser.add_argument(
        "--belgium-official-chunk-size-m",
        type=int,
        default=2000,
        help="Requested chunk size (meters) for official Belgian downloads",
    )
    parser.add_argument(
        "--belgium-mode",
        choices=["auto", "none", "flanders", "wallonia", "both"],
        default="auto",
    )
    parser.add_argument("--merged-root", default="data/dtm/terrain_merged")
    parser.add_argument("--out-dir", default="data/dtm/terrain_merged/output")
    parser.add_argument("--export-gpkg", action="store_true")
    return parser.parse_args()


def run_pipeline(args: argparse.Namespace) -> dict[str, object]:
    project_root = Path(__file__).resolve().parents[3]
    nodes_path = (project_root / args.nodes).resolve()
    edges_path = (project_root / args.edges).resolve()
    ahn_root = (project_root / args.ahn_root).resolve()
    belgium_root = (project_root / args.belgium_root).resolve()
    merged_root = (project_root / args.merged_root).resolve()
    index_dir = merged_root / "index"
    tiles_dir = merged_root / "tiles"
    out_dir = merged_root / "output"
    index_dir.mkdir(parents=True, exist_ok=True)
    tiles_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    fallback_radii_m = [float(x.strip()) for x in args.fallback_radii_m.split(",") if x.strip()]
    manifest_meta = None
    official_be_meta = None

    print(f"[INFO] nodes path: {nodes_path}")
    print(f"[INFO] edges path: {edges_path}")
    graph = load_graph_data(nodes_path, edges_path, source_crs=args.source_crs)
    aoi_bounds = compute_aoi_bounds_28992(graph)
    print(f"[INFO] AOI ({TARGET_CRS}): {aoi_bounds}")

    if args.download_belgium_from_manifest:
        if args.belgium_manifest is None:
            raise RuntimeError("--download-belgium-from-manifest requires --belgium-manifest")
        manifest_path = (project_root / args.belgium_manifest).resolve()
        print(f"[INFO] Downloading Belgium rasters from manifest: {manifest_path}")
        manifest_meta = download_belgium_manifest(
            manifest_path=manifest_path,
            belgium_root=belgium_root,
        )
        print(f"[INFO] Belgium manifest download summary: {manifest_meta}")
    elif args.download_belgium_official:
        print("[INFO] Downloading official Belgian terrain chunks for AOI...")
        official_be_meta = download_belgium_official_sources_for_aoi(
            belgium_root=belgium_root,
            aoi_bounds_28992=aoi_bounds,
            belgium_mode=args.belgium_mode,
            chunk_size_m=int(args.belgium_official_chunk_size_m),
        )
        print(f"[INFO] Belgium official download summary: {official_be_meta}")

    print("[INFO] Preparing AHN sources...")
    ahn_sources, ahn_meta = prepare_ahn_sources(ahn_root=ahn_root, aoi_bounds_28992=aoi_bounds)
    print("[INFO] Preparing Belgium sources...")
    belgium_sources, be_meta = prepare_belgium_sources(
        belgium_root=belgium_root,
        aoi_bounds_28992=aoi_bounds,
        belgium_mode=args.belgium_mode,
    )
    if (
        len(belgium_sources) == 0
        and args.belgium_mode in {"auto", "flanders", "both"}
        and not args.download_belgium_from_manifest
    ):
        print("[INFO] No local Belgium rasters matched AOI; attempting official Flanders WCS download...")
        official_be_meta = download_belgium_official_sources_for_aoi(
            belgium_root=belgium_root,
            aoi_bounds_28992=aoi_bounds,
            belgium_mode=args.belgium_mode,
            chunk_size_m=int(args.belgium_official_chunk_size_m),
        )
        belgium_sources, be_meta = prepare_belgium_sources(
            belgium_root=belgium_root,
            aoi_bounds_28992=aoi_bounds,
            belgium_mode=args.belgium_mode,
        )
    print(f"[INFO] AHN rasters selected: {len(ahn_sources)}")
    print(f"[INFO] Belgium rasters selected: {len(belgium_sources)}")

    # Consolidate all source DTM rasters into one folder to mirror AHN structure.
    consolidated: list[RasterSource] = []
    for src in ahn_sources + belgium_sources:
        prefix = "ahn" if src.source_group == "ahn" else "belgium"
        target_name = f"{prefix}__{src.path.stem}{src.path.suffix}"
        target_path = tiles_dir / target_name
        if not target_path.exists():
            shutil.copy2(src.path, target_path)
        consolidated.append(
            RasterSource(
                source_key=src.source_key,
                source_group=src.source_group,
                path=target_path,
                crs=src.crs,
                nodata=src.nodata,
                width=src.width,
                height=src.height,
                bounds=src.bounds,
                dtype=src.dtype,
            )
        )
    ahn_cons = [s for s in consolidated if s.source_group == "ahn"]
    be_cons = [s for s in consolidated if s.source_group != "ahn"]

    print("[INFO] Building merged elevation raster...")
    merge_meta = build_merged_terrain(
        ahn_sources=ahn_cons,
        belgium_sources=be_cons,
        index_dir=index_dir,
    )

    print("[INFO] Sampling graph from merged elevation...")
    terrain_ds, source_ds = open_merged_datasets(index_dir)
    try:
        nodes_aug, edges_aug, sample_meta = sample_graph_from_merged_raster(
            graph=graph,
            terrain_ds=terrain_ds,
            source_ds=source_ds,
            sample_step_m=float(args.sample_step_m),
            fallback_radii_m=fallback_radii_m,
            max_window_px=int(args.max_fallback_window_px),
        )
    finally:
        terrain_ds.close()
        source_ds.close()

    nodes_out = out_dir / "nodes_with_terrain_merged.parquet"
    edges_out = out_dir / "edges_with_terrain_merged.parquet"
    nodes_aug.to_parquet(nodes_out, index=False)
    edges_aug.to_parquet(edges_out, index=False)

    nodes_csv = out_dir / "nodes_with_terrain_merged.csv"
    edges_csv = out_dir / "edges_with_terrain_merged.csv"
    nodes_aug[["node_id", "x", "y", "z", "z_source"]].to_csv(nodes_csv, index=False)
    edges_aug[["edge_id", "u", "v", "length", "z_mean", "z_min", "z_max", "slope", "z_source_mode"]].to_csv(
        edges_csv, index=False
    )

    gpkg_path = out_dir / "terrain_merged_augmented.gpkg"
    if args.export_gpkg:
        nodes_gdf = gpd.GeoDataFrame(
            nodes_aug.copy(),
            geometry=gpd.points_from_xy(nodes_aug["x"], nodes_aug["y"], crs=TARGET_CRS),
            crs=TARGET_CRS,
        )
        edges_gdf = graph.edges_28992[["edge_id", "geometry"]].copy().merge(
            edges_aug[["edge_id", "z_mean", "z_min", "z_max", "slope", "z_source_mode"]],
            on="edge_id",
            how="left",
        )
        nodes_gdf.to_file(gpkg_path, layer="nodes_with_terrain_merged", driver="GPKG")
        edges_gdf.to_file(gpkg_path, layer="edges_with_terrain_merged", driver="GPKG")

    viz_dir = out_dir / "viz"
    viz_dir.mkdir(parents=True, exist_ok=True)
    source_plot = viz_dir / "node_source_validation_map.png"
    make_source_validation_plot(graph=graph, nodes_aug=nodes_aug, out_png=source_plot)

    # Keep visualization style consistent with AHN pipeline.
    nodes_plot = gpd.GeoDataFrame(
        nodes_aug[["node_id", "z"]].copy(),
        geometry=graph.nodes_28992.geometry,
        crs=TARGET_CRS,
    )
    edges_plot = graph.edges_28992[["edge_id", "geometry"]].copy().merge(
        edges_aug[["edge_id", "z_mean", "z_min", "z_max", "slope"]],
        on="edge_id",
        how="left",
    )

    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot[edges_plot["z_mean"].isna()].plot(ax=ax, color="lightgray", linewidth=0.6, alpha=0.8)
    edges_plot[edges_plot["z_mean"].notna()].plot(
        ax=ax, column="z_mean", cmap="terrain", linewidth=0.8, legend=True
    )
    ax.set_title("Merged Terrain Edge Mean Elevation (z_mean)")
    ax.set_axis_off()
    fig.savefig(viz_dir / "edge_z_mean_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    slope_valid = edges_plot.loc[edges_plot["slope"].notna(), "slope"].astype(float)
    slope_clip = float(slope_valid.abs().quantile(0.98)) if len(slope_valid) else 0.05
    slope_clip = max(slope_clip, 0.01)
    slope_norm = TwoSlopeNorm(vcenter=0.0, vmin=-slope_clip, vmax=slope_clip)

    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot[edges_plot["slope"].isna()].plot(ax=ax, color="lightgray", linewidth=0.6, alpha=0.8)
    edges_plot[edges_plot["slope"].notna()].plot(
        ax=ax,
        column="slope",
        cmap="RdBu_r",
        linewidth=1.0,
        legend=True,
        norm=slope_norm,
    )
    ax.set_title("Merged Terrain Edge Slope")
    ax.set_axis_off()
    fig.savefig(viz_dir / "edge_slope_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    edges_plot["abs_slope"] = edges_plot["slope"].abs()
    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot[edges_plot["abs_slope"].isna()].plot(ax=ax, color="lightgray", linewidth=0.6, alpha=0.8)
    edges_plot[edges_plot["abs_slope"].notna()].plot(
        ax=ax,
        column="abs_slope",
        cmap="magma",
        linewidth=1.0,
        legend=True,
    )
    ax.set_title("Merged Terrain Edge Absolute Slope")
    ax.set_axis_off()
    fig.savefig(viz_dir / "edge_abs_slope_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(12, 10))
    edges_plot.plot(ax=ax, color="#2b2b2b", linewidth=0.2, alpha=0.2)
    nodes_plot[nodes_plot["z"].isna()].plot(ax=ax, color="red", markersize=5, alpha=0.7, label="missing z")
    nodes_plot[nodes_plot["z"].notna()].plot(
        ax=ax, column="z", cmap="viridis", markersize=7, legend=True, alpha=0.8
    )
    ax.set_title("Merged Terrain Node Elevation (z)")
    ax.set_axis_off()
    fig.savefig(viz_dir / "node_z_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10, 5))
    vals = edges_aug["z_mean"].dropna().to_numpy()
    if len(vals) > 0:
        ax.hist(vals, bins=50, color="#2f6db0", alpha=0.85, edgecolor="white")
    ax.set_title("Distribution of Edge Mean Elevation (z_mean)")
    ax.set_xlabel("Elevation")
    ax.set_ylabel("Edge count")
    fig.savefig(viz_dir / "edge_z_mean_hist.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "source_crs_detected": graph.source_crs,
        "target_crs": TARGET_CRS,
        "aoi_bounds_28992": aoi_bounds,
        "node_count": int(len(nodes_aug)),
        "edge_count": int(len(edges_aug)),
        **sample_meta,
        "ahn_meta": ahn_meta,
        "belgium_meta": be_meta,
        "belgium_manifest_download": manifest_meta,
        "belgium_official_download": official_be_meta,
        "merge_meta": merge_meta,
        "output_nodes_parquet": str(nodes_out),
        "output_edges_parquet": str(edges_out),
        "output_nodes_csv": str(nodes_csv),
        "output_edges_csv": str(edges_csv),
        "output_gpkg": str(gpkg_path) if args.export_gpkg else None,
        "visualizations": [
            str(viz_dir / "edge_z_mean_map.png"),
            str(viz_dir / "edge_slope_map.png"),
            str(viz_dir / "edge_abs_slope_map.png"),
            str(viz_dir / "node_z_map.png"),
            str(viz_dir / "edge_z_mean_hist.png"),
            str(source_plot),
        ],
        "dtm_tiles_folder": str(tiles_dir),
        "dtm_tiles_count": int(len(list(tiles_dir.glob("*.tif")))),
    }

    report_path = out_dir / "validation_report.json"
    report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"[OK] nodes -> {nodes_out}")
    print(f"[OK] edges -> {edges_out}")
    print(f"[OK] report -> {report_path}")
    return summary


def main() -> None:
    args = parse_args()
    run_pipeline(args)


if __name__ == "__main__":
    main()
