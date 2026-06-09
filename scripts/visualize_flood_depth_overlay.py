# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from pathlib import Path
import argparse

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.colors import LinearSegmentedColormap, Normalize
from shapely.geometry import LineString
from rasterio.mask import mask

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RASTER = ROOT / "data/reference/klimaateffectatlas/max_flood_depth.tif"
DEFAULT_STUDY_AREA = ROOT / "data/core/study_area.geojson"
DEFAULT_NETWORK_NODES = ROOT / "data/core/nodes.parquet"
DEFAULT_NETWORK_EDGES = ROOT / "data/core/edges.parquet"
DEFAULT_NETWORK_CRS = "EPSG:32631"


def build_colormap() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list(
        "flood_blue",
        ["#ffffff00", "#d0e4ff", "#6fa8ff", "#1d4fa8"],
        N=256,
    )


def load_study_area(path: Path, target_crs) -> gpd.GeoDataFrame:
    study_area = gpd.read_file(path)
    if study_area.crs is None:
        study_area = study_area.set_crs("EPSG:4326", allow_override=True)
    if study_area.crs != target_crs:
        study_area = study_area.to_crs(target_crs)
    return study_area


def load_depth_raster(path: Path, study_area_gdf: gpd.GeoDataFrame) -> tuple[np.ndarray, rasterio.Affine]:
    with rasterio.open(path) as src:
        geoms = [feature["geometry"] for feature in study_area_gdf.__geo_interface__["features"]]
        clipped, clipped_transform = mask(src, geoms, crop=True, all_touched=True, filled=False)
        depth = clipped[0].astype(np.float32)

        if src.nodata is not None:
            depth = np.ma.masked_equal(depth, src.nodata)
        else:
            depth = np.ma.masked_invalid(depth)

        return depth, clipped_transform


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
    if network.empty:
        return network
    if target_crs is not None and network.crs != target_crs:
        network = network.to_crs(target_crs)
    return network


def plot_flood_depth(
    depth: np.ndarray,
    transform: rasterio.Affine,
    study_area: gpd.GeoDataFrame,
    network: gpd.GeoDataFrame | None = None,
    output_path: Path | None = None,
) -> None:
    fig, ax = plt.subplots(figsize=(12, 10))

    if network is not None and not network.empty:
        network.plot(ax=ax, linewidth=0.35, color="#333333", alpha=0.35, zorder=0)

    cmap = build_colormap()
    vmax = float(np.nanpercentile(depth.compressed(), 98)) if np.ma.is_masked(depth) else float(np.nanpercentile(depth, 98))
    vmin = 0.0

    img = ax.imshow(
        depth,
        origin="upper",
        cmap=cmap,
        norm=Normalize(vmin=vmin, vmax=vmax),
        extent=(
            transform.c,
            transform.c + depth.shape[1] * transform.a,
            transform.f + depth.shape[0] * transform.e,
            transform.f,
        ),
        alpha=0.75,
        zorder=1,
    )

    study_area.boundary.plot(ax=ax, edgecolor="#000000", linewidth=2, zorder=2)
    study_area.plot(ax=ax, facecolor="none", edgecolor="#000000", linewidth=1.2, zorder=3)

    cbar = fig.colorbar(img, ax=ax, fraction=0.036, pad=0.04)
    cbar.set_label("Flood depth (m)")

    ax.set_title("Maastricht flood depth overlay")
    ax.set_xlabel("Easting")
    ax.set_ylabel("Northing")
    ax.set_aspect("equal")
    ax.set_xlim(ax.get_xlim())
    ax.set_ylim(ax.get_ylim())

    if output_path is not None:
        fig.savefig(output_path, dpi=200, bbox_inches="tight")
        print(f"Saved overlay figure to {output_path}")
    else:
        plt.show()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Visualize flood depth as a blue gradient overlay on Maastricht study area."
    )
    parser.add_argument(
        "--raster",
        type=Path,
        default=DEFAULT_RASTER,
        help="Path to flood depth raster TIFF file.",
    )
    parser.add_argument(
        "--study-area",
        type=Path,
        default=DEFAULT_STUDY_AREA,
        help="Path to Maastricht study area GeoJSON.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output image file path. If omitted, the plot is shown interactively.",
    )
    args = parser.parse_args()

    with rasterio.open(args.raster) as src:
        raster_crs = src.crs

    study_area = load_study_area(args.study_area, raster_crs)
    depth, transform = load_depth_raster(args.raster, study_area)
    network = load_network(DEFAULT_NETWORK_NODES, DEFAULT_NETWORK_EDGES, DEFAULT_NETWORK_CRS, raster_crs)
    plot_flood_depth(depth, transform, study_area, network=network, output_path=args.output)


if __name__ == "__main__":
    main()
