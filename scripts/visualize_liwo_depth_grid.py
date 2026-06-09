from __future__ import annotations

import argparse
import json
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
from shapely import wkb

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TILE_DIR = ROOT / "data/reference/liwo/tiles"
DEFAULT_METADATA = ROOT / "data/reference/liwo/metadata.json"
DEFAULT_STUDY_AREA = ROOT / "data/core/study_area.geojson"
DEFAULT_NETWORK_EDGES = ROOT / "data/core/edges.parquet"
DEFAULT_NETWORK_CRS = "EPSG:32631"
DEFAULT_OUTPUT_DIR = ROOT / "results/liwo_depth_overlays"
DEFAULT_SAMPLE_INTERVAL_M = 10.0
DEFAULT_CLOSURE_DEPTH_M = 0.30


def build_colormap() -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list(
        "liwo_flood_blue",
        ["#ffffff00", "#d7efff", "#8dccff", "#317fc2", "#08306b"],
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


def load_network(edges_path: Path, source_crs: str, target_crs) -> gpd.GeoDataFrame:
    edges_df = pd.read_parquet(edges_path)
    if "geometry" not in edges_df.columns:
        raise ValueError(f"{edges_path} does not contain a geometry column")
    geometries = edges_df["geometry"].apply(lambda value: wkb.loads(value) if isinstance(value, bytes) else value)
    edges = gpd.GeoDataFrame(edges_df.drop(columns=["geometry"]), geometry=geometries, crs=source_crs)
    if edges.crs != target_crs:
        edges = edges.to_crs(target_crs)
    return edges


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


def plot_overlay(
    title: str,
    depth: np.ma.MaskedArray,
    transform: rasterio.Affine,
    study_area: gpd.GeoDataFrame,
    network: gpd.GeoDataFrame,
    output: Path,
    norm: Normalize,
) -> None:
    fig, ax = plt.subplots(figsize=(12, 10), constrained_layout=True)
    if not network.empty:
        network.plot(ax=ax, linewidth=0.30, color="#2b2b2b", alpha=0.32, zorder=0)

    image = ax.imshow(
        depth,
        origin="upper",
        cmap=build_colormap(),
        norm=norm,
        extent=raster_extent(depth, transform),
        alpha=0.78,
        zorder=1,
    )
    study_area.boundary.plot(ax=ax, edgecolor="#111111", linewidth=1.2, zorder=2)

    vals = depth.compressed()
    vals = vals[np.isfinite(vals) & (vals > 0)]
    max_depth = float(vals.max()) if vals.size else 0.0
    ax.set_title(f"{title}  max {max_depth:.2f} m", fontsize=13)
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_aspect("equal")

    cbar = fig.colorbar(image, ax=ax, fraction=0.036, pad=0.04)
    cbar.set_label("Maximum flood depth (m)")

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)


def plot_grid(
    layers: list[dict[str, object]],
    clipped: dict[str, tuple[np.ma.MaskedArray, rasterio.Affine]],
    study_area: gpd.GeoDataFrame,
    network: gpd.GeoDataFrame,
    output: Path,
    vmax_percentile: float,
) -> None:
    all_positive = positive_values([depth for depth, _ in clipped.values()])
    vmax = float(np.percentile(all_positive, vmax_percentile)) if all_positive.size else 1.0
    vmax = max(vmax, 0.1)
    norm = Normalize(vmin=0.0, vmax=vmax)

    fig, axes = plt.subplots(2, 3, figsize=(16, 10), constrained_layout=True)
    axes_flat = list(axes.flat)
    image = None

    for ax, layer in zip(axes_flat, layers):
        label = str(layer["label"])
        depth, transform = clipped[label]
        if not network.empty:
            network.plot(ax=ax, linewidth=0.25, color="#2b2b2b", alpha=0.30, zorder=0)
        image = ax.imshow(
            depth,
            origin="upper",
            cmap=build_colormap(),
            norm=norm,
            extent=raster_extent(depth, transform),
            alpha=0.78,
            zorder=1,
        )
        study_area.boundary.plot(ax=ax, edgecolor="#111111", linewidth=1.0, zorder=2)
        vals = depth.compressed()
        vals = vals[np.isfinite(vals) & (vals > 0)]
        max_depth = float(vals.max()) if vals.size else 0.0
        ax.set_title(f"{layer['title']}  max {max_depth:.2f} m", fontsize=10)
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_aspect("equal")

    axes_flat[-1].axis("off")
    if image is not None:
        cbar = fig.colorbar(image, ax=axes_flat[:-1], fraction=0.025, pad=0.02)
        cbar.set_label(f"Maximum flood depth (m), shared scale to p{vmax_percentile:g} = {vmax:.2f} m")

    fig.suptitle("Maastricht LIWO Maximum Flood Depth Probability Classes", fontsize=15)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)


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


def max_depth_by_edge(
    raster_path: Path,
    edges: gpd.GeoDataFrame,
    sample_interval_m: float,
) -> pd.Series:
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


def edge_class_summary(
    layers: list[dict[str, object]],
    edges: gpd.GeoDataFrame,
    sample_interval_m: float,
    closure_depth_m: float,
) -> pd.DataFrame:
    rows = []
    for layer in layers:
        max_depth = max_depth_by_edge(Path(layer["path"]), edges, sample_interval_m)
        positive = max_depth[max_depth > 0.0]
        rows.append(
            {
                "liwo_layer": layer["label"],
                "probability_class": layer["probability_class_nl"],
                "approx_return_period_years": layer["approx_return_period_years"],
                "edges": int(len(max_depth)),
                "open": int((max_depth <= 0.0).sum()),
                "speed_constrained_0_0p3": int(((max_depth > 0.0) & (max_depth < closure_depth_m)).sum()),
                "closed_ge_0p3": int((max_depth >= closure_depth_m).sum()),
                "positive": int((max_depth > 0.0).sum()),
                "max_depth_m": float(max_depth.max()) if len(max_depth) else 0.0,
                "p95_positive_m": float(positive.quantile(0.95)) if len(positive) else 0.0,
            }
        )
    return pd.DataFrame(rows)


def load_layers(metadata_path: Path, tile_dir: Path) -> list[dict[str, object]]:
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    layers = []
    for item in metadata["layers"]:
        path = tile_dir / Path(item["file"]).name
        label = str(item["layer"]).replace("MaximaleWaterdiepteNederland_", "")
        layers.append(
            {
                "label": label,
                "title": f"{label} ({item['probability_class_nl']})",
                "path": path,
                "probability_class_nl": item["probability_class_nl"],
                "approx_return_period_years": item["approx_return_period_years"],
            }
        )
    return layers


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot Maastricht LIWO maximum-depth rasters and edge impact summaries.")
    parser.add_argument("--tile-dir", type=Path, default=DEFAULT_TILE_DIR)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--study-area", type=Path, default=DEFAULT_STUDY_AREA)
    parser.add_argument("--network-edges", type=Path, default=DEFAULT_NETWORK_EDGES)
    parser.add_argument("--network-crs", default=DEFAULT_NETWORK_CRS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--vmax-percentile", type=float, default=98.0)
    parser.add_argument("--sample-interval-m", type=float, default=DEFAULT_SAMPLE_INTERVAL_M)
    parser.add_argument("--closure-depth-m", type=float, default=DEFAULT_CLOSURE_DEPTH_M)
    args = parser.parse_args()

    layers = load_layers(args.metadata, args.tile_dir)
    missing = [str(layer["path"]) for layer in layers if not Path(layer["path"]).exists()]
    if missing:
        raise FileNotFoundError("Missing LIWO tile(s): " + ", ".join(missing))

    with rasterio.open(layers[0]["path"]) as src:
        raster_crs = src.crs
    study_area = load_study_area(args.study_area, raster_crs)
    network = load_network(args.network_edges, args.network_crs, raster_crs)

    clipped = {str(layer["label"]): clip_depth(Path(layer["path"]), study_area) for layer in layers}
    all_positive = positive_values([depth for depth, _ in clipped.values()])
    vmax = float(np.percentile(all_positive, args.vmax_percentile)) if all_positive.size else 1.0
    norm = Normalize(vmin=0.0, vmax=max(vmax, 0.1))

    args.output_dir.mkdir(parents=True, exist_ok=True)
    for layer in layers:
        label = str(layer["label"])
        depth, transform = clipped[label]
        output = args.output_dir / f"maastricht_liwo_{label}_overlay.png"
        plot_overlay(str(layer["title"]), depth, transform, study_area, network, output, norm)
        print(f"Saved LIWO overlay to {output}")

    grid_output = args.output_dir / "maastricht_liwo_max_depth_shared_scale_grid.png"
    plot_grid(layers, clipped, study_area, network, grid_output, args.vmax_percentile)
    print(f"Saved LIWO shared-scale grid to {grid_output}")

    summary = edge_class_summary(layers, network, args.sample_interval_m, args.closure_depth_m)
    summary_output = args.output_dir / "maastricht_liwo_edge_depth_class_counts.csv"
    summary.to_csv(summary_output, index=False)
    print(f"Saved LIWO edge depth summary to {summary_output}")


if __name__ == "__main__":
    main()
