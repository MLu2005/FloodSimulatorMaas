from __future__ import annotations

from typing import Iterable

import numpy as np
import pandas as pd


def safe_normalize(values: pd.Series) -> pd.Series:
    """Normalize to [0, 1] with a stable fallback when variance is zero."""
    vals = values.astype(float)
    vmin = float(vals.min())
    vmax = float(vals.max())
    if vmax <= vmin:
        return pd.Series([0.5] * len(vals), index=vals.index, dtype=float)
    return (vals - vmin) / (vmax - vmin)


def inverse_distance_score(
    distances: pd.Series,
    max_distance: float,
) -> pd.Series:
    """Convert distance to [0,1] where shorter distance means higher susceptibility."""
    if max_distance <= 0:
        raise ValueError("max_distance must be positive")
    d = distances.astype(float).clip(lower=0.0, upper=max_distance)
    return 1.0 - (d / max_distance)


def parse_geometry_series(geometry: Iterable[object]) -> list[object]:
    """Parse WKB/WKT geometries to shapely objects."""
    try:
        from shapely import wkb, wkt
    except Exception as exc:
        raise RuntimeError("shapely is required for geometry operations") from exc

    out: list[object] = []
    for g in geometry:
        if g is None or (isinstance(g, float) and np.isnan(g)):
            out.append(None)
            continue
        if isinstance(g, (bytes, bytearray, memoryview)):
            try:
                out.append(wkb.loads(bytes(g)))
            except Exception:
                out.append(None)
            continue
        if isinstance(g, str):
            try:
                out.append(wkt.loads(g))
            except Exception:
                out.append(None)
            continue
        out.append(g)
    return out


def nearest_geometry_info(
    sources: list[object],
    targets: list[object],
    target_types: list[str],
) -> tuple[np.ndarray, list[str]]:
    """For each source geometry, compute nearest target distance and nearest target type."""
    try:
        from shapely.strtree import STRtree
    except Exception as exc:
        raise RuntimeError("shapely STRtree is required for nearest-distance queries") from exc

    valid_targets = [(g, t) for g, t in zip(targets, target_types) if g is not None]
    if not valid_targets:
        n = len(sources)
        return np.full(n, np.nan, dtype=float), ["unknown"] * n

    tg_geoms = [x[0] for x in valid_targets]
    tg_types = [x[1] for x in valid_targets]
    tree = STRtree(tg_geoms)
    geom_key_to_index = {}
    for i, g in enumerate(tg_geoms):
        try:
            geom_key_to_index[g.wkb] = i
        except Exception:
            geom_key_to_index[str(g)] = i

    dists = np.full(len(sources), np.nan, dtype=float)
    types = ["unknown"] * len(sources)
    for i, src in enumerate(sources):
        if src is None:
            continue
        nearest = tree.nearest(src)
        if nearest is None:
            continue
        if isinstance(nearest, (int, np.integer)):
            idx = int(nearest)
            nearest_geom = tg_geoms[idx]
        else:
            nearest_geom = nearest
            try:
                idx = geom_key_to_index[nearest_geom.wkb]
            except Exception:
                idx = geom_key_to_index[str(nearest_geom)]
        dists[i] = float(src.distance(nearest_geom))
        types[i] = tg_types[idx]
    return dists, types
