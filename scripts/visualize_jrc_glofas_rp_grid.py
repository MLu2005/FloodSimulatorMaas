# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import LinearSegmentedColormap, Normalize
from rasterio.mask import mask
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TILE_DIR = ROOT / "data/reference/jrc_glofas/tiles"
DEFAULT_STUDY_AREA = ROOT / "data/core/study_area.geojson"
DEFAULT_NETWORK_NODES = ROOT / "data/core/nodes.parquet"
DEFAULT_NETWORK_EDGES = ROOT / "data/core/edges.parquet"
DEFAULT_NETWORK_CRS = "EPSG:32631"
DEFAULT_OUTPUT = ROOT / "results/jrc_glofas_rp_overlays/maastricht_jrc_glofas_rp_shared_scale_grid.png"
RETURN_PERIODS = ("RP10", "RP20", "RP50", "RP75", "RP100", "RP200", "RP500")


def build_colormap() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list(
        "jrc_flood_blue",
        ["#ffffff00", "#d8ecff", "#7bbcff", "#2f78c6", "#08306b"],
        N=256,
    )


def raster_extent(depth: np.ndarray, transform: rasterio.Affine) -> tuple[float, float, float, float]:
    return (
        transform.c,
        transform.c + depth.shape[1] * transform.a,
        transform.f + depth.shape[0] * transform.e,
        transform.f,
    )


def load_study_area(path: Path, target_crs) -> gpd.GeoDataFrame:
    study_area = gpd.read_file(path)
    if study_area.crs is None:
        study_area = study_area.set_crs("EPSG:4326", allow_override=True)
    if study_area.crs != target_crs:
        study_area = study_area.to_crs(target_crs)
    return study_area


def load_network(nodes_path: Path, edges_path: Path, source_crs: str, target_crs) -> gpd.GeoDataFrame:
    nodes_df = pd.read_parquet(nodes_path, columns=["node_id", "x", "y"])
    nodes_gdf = gpd.GeoDataFrame(
        nodes_df,
        geometry=gpd.points_from_xy(nodes_df["x"], nodes_df["y"]),
        crs=source_crs,
    ).set_index("node_id")

    edges = pd.read_parquet(edges_path, columns=["u", "v"])
    edge_geoms = []
    for edge in edges.itertuples(index=False):
        try:
            start = nodes_gdf.loc[edge.u].geometry
            end = nodes_gdf.loc[edge.v].geometry
        except KeyError:
            continue
        edge_geoms.append(LineString([start, end]))

    network = gpd.GeoDataFrame(geometry=edge_geoms, crs=source_crs)
    if not network.empty and network.crs != target_crs:
        network = network.to_crs(target_crs)
    return network


def clip_depth(path: Path, study_area: gpd.GeoDataFrame) -> tuple[np.ma.MaskedArray, rasterio.Affine]:
    with rasterio.open(path) as src:
        area = study_area.to_crs(src.crs)
        geoms = [feature["geometry"] for feature in area.__geo_interface__["features"]]
        clipped, transform = mask(src, geoms, crop=True, all_touched=True, filled=False)
        depth = clipped[0].astype(np.float32)
        if src.nodata is not None:
            depth = np.ma.masked_equal(depth, src.nodata)
        depth = np.ma.masked_invalid(depth)
        return depth, transform


def positive_values(depths: list[np.ma.MaskedArray]) -> np.ndarray:
    values = []
    for depth in depths:
        vals = depth.compressed()
        vals = vals[np.isfinite(vals) & (vals > 0)]
        if vals.size:
            values.append(vals)
    if not values:
        return np.array([], dtype=np.float32)
    return np.concatenate(values).astype(np.float32)


def plot_grid(
    rasters: dict[str, Path],
    study_area_path: Path,
    output: Path,
    vmax_percentile: float,
) -> None:
    first_raster = next(iter(rasters.values()))
    with rasterio.open(first_raster) as src:
        raster_crs = src.crs

    study_area = load_study_area(study_area_path, raster_crs)
    network = load_network(DEFAULT_NETWORK_NODES, DEFAULT_NETWORK_EDGES, DEFAULT_NETWORK_CRS, raster_crs)

    clipped: dict[str, tuple[np.ma.MaskedArray, rasterio.Affine]] = {
        rp: clip_depth(path, study_area) for rp, path in rasters.items()
    }
    all_positive = positive_values([depth for depth, _ in clipped.values()])
    vmax = float(np.percentile(all_positive, vmax_percentile)) if all_positive.size else 1.0
    vmax = max(vmax, 0.1)

    cmap = build_colormap()
    norm = Normalize(vmin=0.0, vmax=vmax)
    fig, axes = plt.subplots(2, 4, figsize=(18, 9), constrained_layout=True)
    axes_flat = list(axes.flat)
    image = None

    for ax, rp in zip(axes_flat, rasters):
        depth, transform = clipped[rp]
        if not network.empty:
            network.plot(ax=ax, linewidth=0.25, color="#2b2b2b", alpha=0.30, zorder=0)
        image = ax.imshow(
            depth,
            origin="upper",
            cmap=cmap,
            norm=norm,
            extent=raster_extent(depth, transform),
            alpha=0.78,
            zorder=1,
        )
        study_area.boundary.plot(ax=ax, edgecolor="#111111", linewidth=1.0, zorder=2)
        vals = depth.compressed()
        vals = vals[np.isfinite(vals) & (vals > 0)]
        max_depth = float(vals.max()) if vals.size else 0.0
        ax.set_title(f"{rp}  max {max_depth:.2f} m", fontsize=11)
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_aspect("equal")

    axes_flat[-1].axis("off")
    if image is not None:
        cbar = fig.colorbar(image, ax=axes_flat[:-1], fraction=0.025, pad=0.02)
        cbar.set_label(f"Flood depth (m), shared scale to p{vmax_percentile:g} = {vmax:.2f} m")

    fig.suptitle("Maastricht JRC/GloFAS Flood Depth Return Periods", fontsize=15)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved shared-scale RP grid to {output}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot all Maastricht JRC/GloFAS return-period rasters with one shared color scale.")
    parser.add_argument("--tile-dir", type=Path, default=DEFAULT_TILE_DIR)
    parser.add_argument("--study-area", type=Path, default=DEFAULT_STUDY_AREA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--tile-prefix", default="ID113_N60_W0")
    parser.add_argument("--vmax-percentile", type=float, default=98.0)
    args = parser.parse_args()

    rasters = {
        rp: args.tile_dir / f"{args.tile_prefix}_{rp}_depth.tif"
        for rp in RETURN_PERIODS
    }
    missing = [str(path) for path in rasters.values() if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing JRC/GloFAS tile(s): " + ", ".join(missing))

    plot_grid(
        rasters=rasters,
        study_area_path=args.study_area,
        output=args.output,
        vmax_percentile=args.vmax_percentile,
    )


if __name__ == "__main__":
    main()
