# Co-authored-by: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import Window

from flood_evac.elevation.ahn4.augment import GraphData, densify_line_points


# writer: Omar
def _valid(v: float, nodata: float | None) -> bool:
    if not np.isfinite(v):
        return False
    if nodata is None:
        return True
    return not np.isclose(v, nodata)


# writer: Omar
def sample_value_with_fallback(
    ds: rasterio.io.DatasetReader,
    point: tuple[float, float],
    nodata: float | None,
    radii_m: list[float],
    max_window_px: int,
) -> tuple[float | None, bool]:
    x, y = point
    val = float(next(ds.sample([(x, y)]))[0])
    if _valid(val, nodata):
        return val, False

    for radius in radii_m:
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
        vals = [float(v[0]) for v in ds.sample(candidates)]
        valid = [v for v in vals if _valid(v, nodata)]
        if valid:
            return float(np.mean(valid)), True

    row, col = ds.index(x, y)
    for rpx in range(1, max_window_px + 1):
        c0 = max(0, col - rpx)
        r0 = max(0, row - rpx)
        c1 = min(ds.width - 1, col + rpx)
        r1 = min(ds.height - 1, row + rpx)
        w = c1 - c0 + 1
        h = r1 - r0 + 1
        if w <= 0 or h <= 0:
            continue
        arr = ds.read(1, window=Window(c0, r0, w, h), masked=False)
        m = np.isfinite(arr)
        if nodata is not None:
            m &= ~np.isclose(arr, nodata)
        if not m.any():
            continue
        rr, cc = np.where(m)
        cr = row - r0
        cc0 = col - c0
        d2 = (rr - cr) ** 2 + (cc - cc0) ** 2
        idx = int(np.argmin(d2))
        return float(arr[rr[idx], cc[idx]]), True
    return None, False


# writer: Omar
def sample_source_code(source_ds: rasterio.io.DatasetReader, point: tuple[float, float]) -> int:
    code = int(round(float(next(source_ds.sample([point]))[0])))
    return code if code in (0, 1, 2) else 0


# writer: Omar
def sample_graph_from_merged_raster(
    graph: GraphData,
    terrain_ds: rasterio.io.DatasetReader,
    source_ds: rasterio.io.DatasetReader,
    sample_step_m: float,
    fallback_radii_m: list[float],
    max_window_px: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    nodata = terrain_ds.nodata
    nodes_aug = graph.nodes.copy()
    edges_aug = graph.edges.copy()
    nodes_rd = graph.nodes_28992.copy()
    edges_rd = graph.edges_28992.copy()

    node_z: list[float | None] = []
    node_src: list[str] = []
    node_missing = 0
    node_fallback = 0
    source_counter = Counter()

    for geom in nodes_rd.geometry:
        p = (float(geom.x), float(geom.y))
        val, used_fb = sample_value_with_fallback(
            terrain_ds, p, nodata, fallback_radii_m, max_window_px
        )
        sc = sample_source_code(source_ds, p)
        source_label = "ahn" if sc == 1 else "belgium" if sc == 2 else "unresolved"
        source_counter[source_label] += 1
        if used_fb:
            node_fallback += 1
        if val is None:
            node_missing += 1
            source_label = "unresolved"
        node_z.append(val)
        node_src.append(source_label)

    nodes_aug["z"] = node_z
    nodes_aug["z_source"] = node_src

    z_mean, z_min, z_max, slope = [], [], [], []
    edge_missing_stats = 0
    edge_missing_points = 0
    edge_fallback_points = 0
    edge_source_mode: list[str] = []
    edge_source_counts = Counter()

    for row in edges_rd.itertuples(index=False):
        geom = row.geometry
        if geom is None or geom.is_empty:
            z_mean.append(None)
            z_min.append(None)
            z_max.append(None)
            slope.append(None)
            edge_source_mode.append("unresolved")
            edge_missing_stats += 1
            continue

        points = densify_line_points(geom, sample_step_m)
        if not points:
            z_mean.append(None)
            z_min.append(None)
            z_max.append(None)
            slope.append(None)
            edge_source_mode.append("unresolved")
            edge_missing_stats += 1
            continue

        vals = []
        src_codes = []
        for p in points:
            v, fb = sample_value_with_fallback(
                terrain_ds, p, nodata, fallback_radii_m, max_window_px
            )
            if fb:
                edge_fallback_points += 1
            src_codes.append(sample_source_code(source_ds, p))
            if v is None:
                edge_missing_points += 1
                continue
            vals.append(v)

        if not vals:
            z_mean.append(None)
            z_min.append(None)
            z_max.append(None)
            slope.append(None)
            edge_source_mode.append("unresolved")
            edge_missing_stats += 1
            continue

        arr = np.asarray(vals, dtype=float)
        z_mean.append(float(arr.mean()))
        z_min.append(float(arr.min()))
        z_max.append(float(arr.max()))

        sv, _ = sample_value_with_fallback(
            terrain_ds, points[0], nodata, fallback_radii_m, max_window_px
        )
        ev, _ = sample_value_with_fallback(
            terrain_ds, points[-1], nodata, fallback_radii_m, max_window_px
        )
        length = float(getattr(row, "length", 0.0))
        if sv is None or ev is None or length <= 0:
            slope.append(None)
        else:
            slope.append(float((ev - sv) / length))

        src_valid = [c for c in src_codes if c in (1, 2)]
        if not src_valid:
            mode = "unresolved"
        else:
            c = Counter(src_valid)
            mode = "ahn" if c[1] >= c[2] else "belgium"
        edge_source_counts[mode] += 1
        edge_source_mode.append(mode)

    edges_aug["z_mean"] = z_mean
    edges_aug["z_min"] = z_min
    edges_aug["z_max"] = z_max
    edges_aug["slope"] = slope
    edges_aug["z_source_mode"] = edge_source_mode

    report = {
        "node_missing_z_count": int(node_missing),
        "node_fallback_used_count": int(node_fallback),
        "node_source_counts": {
            "ahn": int(source_counter.get("ahn", 0)),
            "belgium": int(source_counter.get("belgium", 0)),
            "unresolved": int(source_counter.get("unresolved", 0)),
        },
        "edge_missing_points_count": int(edge_missing_points),
        "edge_fallback_points_count": int(edge_fallback_points),
        "edge_missing_stats_count": int(edge_missing_stats),
        "edge_source_mode_counts": {
            "ahn": int(edge_source_counts.get("ahn", 0)),
            "belgium": int(edge_source_counts.get("belgium", 0)),
            "unresolved": int(edge_source_counts.get("unresolved", 0)),
        },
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
    }
    return nodes_aug, edges_aug, report

