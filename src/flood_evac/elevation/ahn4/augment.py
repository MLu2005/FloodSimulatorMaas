"""
It handles loading our graph data, wrangling coordinate reference systems, 
merging AHN4 tiles into a continuous mosaic, and carefully sampling elevation values
It includes a robust fallback search for when roads run over missing pixels
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.merge import merge
from rasterio.windows import Window
from shapely.geometry import LineString, MultiLineString, Point, box

TARGET_CRS = "EPSG:28992"


@dataclass(frozen=True)
class GraphData:
    nodes: pd.DataFrame
    edges: pd.DataFrame
    nodes_28992: gpd.GeoDataFrame
    edges_28992: gpd.GeoDataFrame
    source_crs: str


# writer: Omar
def _ensure_geometry(df: pd.DataFrame, crs: str) -> gpd.GeoDataFrame:
    out = df.copy()
    sample = out["geometry"].dropna().iloc[0] if not out["geometry"].dropna().empty else None
    if isinstance(sample, (bytes, bytearray, memoryview)):
        out["geometry"] = gpd.GeoSeries.from_wkb(out["geometry"], crs=crs)
    else:
        out["geometry"] = gpd.GeoSeries(out["geometry"], crs=crs)
    return gpd.GeoDataFrame(out, geometry="geometry", crs=crs)


# writer: Omar
def detect_source_crs(nodes: pd.DataFrame) -> str:
    x = pd.to_numeric(nodes["x"], errors="coerce")
    y = pd.to_numeric(nodes["y"], errors="coerce")
    finite = x.notna() & y.notna()
    if not finite.any():
        return "EPSG:32631"

    xs = x[finite]
    ys = y[finite]
    if (
        xs.between(-180.0, 180.0).all()
        and ys.between(-90.0, 90.0).all()
    ):
        return "EPSG:4326"
    return "EPSG:32631"


# writer: Omar
def load_graph_data(nodes_path: Path, edges_path: Path, source_crs: str | None = None) -> GraphData:
    nodes = pd.read_parquet(nodes_path).copy()
    edges = pd.read_parquet(edges_path).copy()
    if "node_id" not in nodes.columns:
        raise KeyError("nodes parquet missing node_id")
    if "edge_id" not in edges.columns:
        raise KeyError("edges parquet missing edge_id")
    if "geometry" not in edges.columns:
        raise KeyError("edges parquet missing geometry")
    if "x" not in nodes.columns or "y" not in nodes.columns:
        raise KeyError("nodes parquet must contain x and y columns")

    src_crs = source_crs or detect_source_crs(nodes)
    edges_gdf = _ensure_geometry(edges, src_crs)

    nodes_geom = gpd.GeoSeries(
        [Point(float(x), float(y)) for x, y in zip(nodes["x"], nodes["y"])],
        crs=src_crs,
    )
    nodes_gdf = gpd.GeoDataFrame(nodes.copy(), geometry=nodes_geom, crs=src_crs)

    if src_crs == "EPSG:4326":
        transformer = Transformer.from_crs("EPSG:4326", TARGET_CRS, always_xy=True)
        xr, yr = transformer.transform(nodes["x"].astype(float).to_numpy(), nodes["y"].astype(float).to_numpy())
        nodes["x"] = xr
        nodes["y"] = yr
        nodes_gdf = gpd.GeoDataFrame(
            nodes.copy(),
            geometry=gpd.GeoSeries([Point(float(x), float(y)) for x, y in zip(xr, yr)], crs=TARGET_CRS),
            crs=TARGET_CRS,
        )
        edges_gdf = edges_gdf.to_crs(TARGET_CRS)
    else:
        nodes_gdf = nodes_gdf.to_crs(TARGET_CRS)
        edges_gdf = edges_gdf.to_crs(TARGET_CRS)

    return GraphData(
        nodes=nodes,
        edges=edges,
        nodes_28992=nodes_gdf,
        edges_28992=edges_gdf,
        source_crs=src_crs,
    )


# writer: Omar
def compute_aoi_bounds_28992(graph: GraphData) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = graph.edges_28992.total_bounds
    return float(minx), float(miny), float(maxx), float(maxy)


# writer: Omar
def filter_tiles_for_aoi(
    tile_catalog: list[dict[str, object]] | list,
    aoi_bounds_28992: tuple[float, float, float, float],
) -> list:
    aoi_geom = box(*aoi_bounds_28992)
    selected = []
    for tile in tile_catalog:
        bounds = tile.bounds_28992
        if box(*bounds).intersects(aoi_geom):
            selected.append(tile)
    return selected


# writer: Omar
def build_mosaic(tile_paths: list[Path]) -> tuple[np.ndarray, dict, object]:
    sources = [rasterio.open(path) for path in tile_paths]
    try:
        # Force a safe nodata sentinel for float32 to avoid merge-time nodata coercion to zeros.
        merge_nodata = -9999.0
        mosaic, transform = merge(sources, nodata=merge_nodata)
        profile = sources[0].profile.copy()
        profile.update(
            {
                "height": mosaic.shape[1],
                "width": mosaic.shape[2],
                "transform": transform,
                "count": mosaic.shape[0],
                "dtype": "float32",
                "nodata": merge_nodata,
            }
        )
        crs = sources[0].crs
        if crs is None:
            raise RuntimeError("Raster CRS missing")
    finally:
        for src in sources:
            src.close()
    return mosaic, profile, crs


# writer: Omar
def _line_parts(geom: LineString | MultiLineString) -> Iterable[LineString]:
    if isinstance(geom, LineString):
        yield geom
    elif isinstance(geom, MultiLineString):
        for part in geom.geoms:
            yield part


# writer: Omar
def densify_line_points(geom: LineString | MultiLineString, step_m: float) -> list[tuple[float, float]]:
    points: list[tuple[float, float]] = []
    for line in _line_parts(geom):
        length = float(line.length)
        if length <= 0:
            continue
        distances = np.arange(0.0, length, step_m)
        if len(distances) == 0 or not math.isclose(float(distances[-1]), length, rel_tol=0.0, abs_tol=1e-6):
            distances = np.append(distances, length)
        for d in distances:
            p = line.interpolate(float(d))
            points.append((float(p.x), float(p.y)))
    return points


# writer: Omar
def _valid_value(value: float, nodata: float | None) -> bool:
    if not np.isfinite(value):
        return False
    if nodata is None:
        return True
    return not np.isclose(value, nodata)


# writer: Omar
def sample_with_fallback(
    dataset: rasterio.io.DatasetReader,
    point: tuple[float, float],
    nodata: float | None,
    fallback_radii_m: list[float],
    max_window_px: int,
) -> tuple[float | None, bool]:
    x, y = point
    val = float(next(dataset.sample([(x, y)]))[0])
    if _valid_value(val, nodata):
        return val, False

    for radius in fallback_radii_m:
        candidates = [
            (x + radius, y),
            (x - radius, y),
            (x, y + radius),
            (x, y - radius),
            (x + radius, y + radius),
            (x - radius, y + radius),
            (x + radius, y - radius),
            (x - radius, y - radius),
        ]
        values = [float(v[0]) for v in dataset.sample(candidates)]
        valid = [v for v in values if _valid_value(v, nodata)]
        if valid:
            return float(np.mean(valid)), True

    # Final fallback: search nearest valid pixel in expanding window around the point.
    row, col = dataset.index(x, y)
    for radius_px in range(1, max_window_px + 1):
        c0 = max(0, col - radius_px)
        r0 = max(0, row - radius_px)
        c1 = min(dataset.width - 1, col + radius_px)
        r1 = min(dataset.height - 1, row + radius_px)
        w = c1 - c0 + 1
        h = r1 - r0 + 1
        if w <= 0 or h <= 0:
            continue

        window = Window(c0, r0, w, h)
        arr = dataset.read(1, window=window, masked=False)
        valid_mask = np.isfinite(arr)
        if nodata is not None:
            valid_mask &= ~np.isclose(arr, nodata)
        if not valid_mask.any():
            continue

        rr, cc = np.where(valid_mask)
        # center inside current clipped window
        center_r = row - r0
        center_c = col - c0
        d2 = (rr - center_r) ** 2 + (cc - center_c) ** 2
        idx = int(np.argmin(d2))
        return float(arr[rr[idx], cc[idx]]), True
    return None, False


# writer: Omar
def augment_nodes_and_edges(
    graph: GraphData,
    tile_paths: list[Path],
    sample_step_m: float,
    fallback_radii_m: list[float],
    max_window_px: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    mosaic, profile, raster_crs = build_mosaic(tile_paths)
    if str(raster_crs).upper() != TARGET_CRS:
        raise RuntimeError(f"Expected AHN raster in {TARGET_CRS}, got {raster_crs}")

    with MemoryFile() as memfile:
        with memfile.open(**profile) as ds:
            ds.write(mosaic)
            nodata = ds.nodata

            nodes_aug = graph.nodes.copy()
            edges_aug = graph.edges.copy()
            nodes_rd = graph.nodes_28992.copy()
            edges_rd = graph.edges_28992.copy()

            node_z: list[float | None] = []
            node_missing = 0
            node_fallback_used = 0
            for geom in nodes_rd.geometry:
                val, fallback_used = sample_with_fallback(
                    dataset=ds,
                    point=(float(geom.x), float(geom.y)),
                    nodata=nodata,
                    fallback_radii_m=fallback_radii_m,
                    max_window_px=max_window_px,
                )
                if val is None:
                    node_missing += 1
                if fallback_used:
                    node_fallback_used += 1
                node_z.append(val)
            nodes_aug["z"] = node_z

            z_means: list[float | None] = []
            z_mins: list[float | None] = []
            z_maxs: list[float | None] = []
            slopes: list[float | None] = []
            edge_missing_points_total = 0
            edge_fallback_points_total = 0
            edge_missing_edges = 0

            for row in edges_rd.itertuples(index=False):
                geom = row.geometry
                if geom is None or geom.is_empty:
                    z_means.append(None)
                    z_mins.append(None)
                    z_maxs.append(None)
                    slopes.append(None)
                    edge_missing_edges += 1
                    continue

                points = densify_line_points(geom, step_m=sample_step_m)
                if not points:
                    z_means.append(None)
                    z_mins.append(None)
                    z_maxs.append(None)
                    slopes.append(None)
                    edge_missing_edges += 1
                    continue

                sampled: list[float] = []
                for p in points:
                    val, fallback_used = sample_with_fallback(
                        ds,
                        p,
                        nodata,
                        fallback_radii_m,
                        max_window_px=max_window_px,
                    )
                    if val is None:
                        edge_missing_points_total += 1
                        continue
                    if fallback_used:
                        edge_fallback_points_total += 1
                    sampled.append(val)

                if not sampled:
                    z_means.append(None)
                    z_mins.append(None)
                    z_maxs.append(None)
                    slopes.append(None)
                    edge_missing_edges += 1
                    continue

                z_arr = np.asarray(sampled, dtype=float)
                z_mean = float(np.mean(z_arr))
                z_min = float(np.min(z_arr))
                z_max = float(np.max(z_arr))

                start_val, _ = sample_with_fallback(
                    ds, points[0], nodata, fallback_radii_m, max_window_px=max_window_px
                )
                end_val, _ = sample_with_fallback(
                    ds, points[-1], nodata, fallback_radii_m, max_window_px=max_window_px
                )
                length = float(getattr(row, "length", 0.0))
                if start_val is None or end_val is None or length <= 0:
                    slope = None
                else:
                    slope = float((end_val - start_val) / length)

                z_means.append(z_mean)
                z_mins.append(z_min)
                z_maxs.append(z_max)
                slopes.append(slope)

            edges_aug["z_mean"] = z_means
            edges_aug["z_min"] = z_mins
            edges_aug["z_max"] = z_maxs
            edges_aug["slope"] = slopes

    report = {
        "source_crs_detected": graph.source_crs,
        "target_crs": TARGET_CRS,
        "node_count": int(len(nodes_aug)),
        "edge_count": int(len(edges_aug)),
        "node_missing_z_count": int(node_missing),
        "node_fallback_used_count": int(node_fallback_used),
        "edge_missing_points_count": int(edge_missing_points_total),
        "edge_fallback_points_count": int(edge_fallback_points_total),
        "edge_missing_stats_count": int(edge_missing_edges),
        "node_z_min": float(np.nanmin(pd.to_numeric(nodes_aug["z"], errors="coerce")))
        if nodes_aug["z"].notna().any()
        else None,
        "node_z_max": float(np.nanmax(pd.to_numeric(nodes_aug["z"], errors="coerce")))
        if nodes_aug["z"].notna().any()
        else None,
        "edge_z_min": float(np.nanmin(pd.to_numeric(edges_aug["z_min"], errors="coerce")))
        if edges_aug["z_min"].notna().any()
        else None,
        "edge_z_max": float(np.nanmax(pd.to_numeric(edges_aug["z_max"], errors="coerce")))
        if edges_aug["z_max"].notna().any()
        else None,
        "fallback_window_px": int(max_window_px),
    }
    return nodes_aug, edges_aug, report
