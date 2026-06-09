# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform
from shapely import wkb


def _edge_sample_points(edges: pd.DataFrame, sample_step_m: float) -> pd.DataFrame:
    rows: list[dict[str, float | int]] = []
    for edge_id, geometry in zip(edges["edge_id"], edges["geometry"]):
        if geometry is None:
            continue
        geom = wkb.loads(geometry)
        if geom.is_empty:
            continue
        length = float(geom.length)
        sample_count = max(2, int(np.ceil(length / sample_step_m)) + 1)
        for distance in np.linspace(0.0, length, sample_count):
            point = geom.interpolate(float(distance))
            rows.append({"edge_id": int(edge_id), "x": float(point.x), "y": float(point.y)})
    return pd.DataFrame(rows)


def sample_edge_depths_for_raster(
    *,
    edges: pd.DataFrame,
    sample_points: pd.DataFrame,
    raster_path: Path,
    rp: str,
    network_crs: str,
) -> pd.DataFrame:
    """Sample one JRC/GloFAS raster and aggregate max depth per edge."""
    if not raster_path.exists():
        raise FileNotFoundError(f"Missing raster for {rp}: {raster_path}")

    with rasterio.open(raster_path) as src:
        xs, ys = transform(
            network_crs,
            src.crs,
            sample_points["x"].astype(float).to_list(),
            sample_points["y"].astype(float).to_list(),
        )
        coords = list(zip(xs, ys))
        values = np.asarray([value[0] for value in src.sample(coords)], dtype=float)
        values[~np.isfinite(values)] = 0.0
        if src.nodata is not None:
            values[values == src.nodata] = 0.0
        values[values < 0.0] = 0.0

    samples = sample_points[["edge_id"]].copy()
    samples["depth_m"] = values
    grouped = samples.groupby("edge_id", sort=False)["depth_m"]
    sampled = pd.DataFrame(
        {
            "edge_id": grouped.max().index.astype(int),
            "max_depth_m": grouped.max().to_numpy(dtype=float),
            "sample_count": grouped.size().to_numpy(dtype=int),
            "positive_sample_count": grouped.apply(lambda s: int((s > 0.0).sum())).to_numpy(dtype=int),
        }
    )

    all_edges = pd.DataFrame({"edge_id": edges["edge_id"].astype(int)})
    out = all_edges.merge(sampled, on="edge_id", how="left")
    out["max_depth_m"] = out["max_depth_m"].fillna(0.0).astype(float)
    out["sample_count"] = out["sample_count"].fillna(0).astype(int)
    out["positive_sample_count"] = out["positive_sample_count"].fillna(0).astype(int)
    out.insert(0, "rp", rp)
    out["raster_path"] = str(raster_path)
    return out


def sample_edge_depths(
    *,
    edges_path: Path,
    raster_paths: dict[str, Path],
    network_crs: str,
    sample_step_m: float,
) -> pd.DataFrame:
    """Sample every configured RP raster onto every edge."""
    edges = pd.read_parquet(edges_path, columns=["edge_id", "geometry"])
    sample_points = _edge_sample_points(edges, sample_step_m)
    if sample_points.empty:
        raise ValueError("No edge sample points generated from edge geometries")

    tables = [
        sample_edge_depths_for_raster(
            edges=edges,
            sample_points=sample_points,
            raster_path=path,
            rp=rp,
            network_crs=network_crs,
        )
        for rp, path in raster_paths.items()
    ]
    return pd.concat(tables, ignore_index=True)
