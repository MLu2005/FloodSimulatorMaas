from __future__ import annotations

from collections import defaultdict, deque
from typing import Callable

import numpy as np
import pandas as pd

from flood_evac.risk_models.base.spatial import (
    inverse_distance_score,
    nearest_geometry_info,
    parse_geometry_series,
    safe_normalize,
)
from flood_evac.risk_models.model1_static_susceptibility.config import Model1Config


def _detect_endpoint_cols(edges: pd.DataFrame) -> tuple[str, str]:
    if {"u", "v"}.issubset(edges.columns):
        return "u", "v"
    if {"source", "target"}.issubset(edges.columns):
        return "source", "target"
    raise ValueError("edges require either (u,v) or (source,target) columns")


def _normalize_water_type(row: pd.Series) -> str:
    waterway = str(row.get("waterway", "") or "").strip().lower()
    natural = str(row.get("natural", "") or "").strip().lower()
    if waterway == "river":
        return "river"
    if waterway in {"canal", "stream", "ditch", "drain"}:
        return "canal"
    if natural == "water":
        return "natural_water"
    return "unknown"


def _infer_point_geometries(nodes: pd.DataFrame) -> list[object]:
    try:
        from shapely.geometry import Point
    except Exception as exc:
        raise RuntimeError("shapely is required for Model 1 spatial features") from exc

    if {"x", "y"}.issubset(nodes.columns):
        return [Point(float(x), float(y)) for x, y in zip(nodes["x"], nodes["y"])]

    geom = parse_geometry_series(nodes["geometry"])
    out: list[object] = []
    for g in geom:
        if g is None:
            out.append(None)
            continue
        centroid = g.centroid
        out.append(centroid)
    return out


def _infer_edge_geometries(edges: pd.DataFrame) -> list[object]:
    if "geometry" not in edges.columns:
        return [None] * len(edges)
    return parse_geometry_series(edges["geometry"])


def _adjacency_map(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    src_col: str,
    dst_col: str,
) -> dict[int, set[int]]:
    node_ids = set(nodes["node_id"].astype(int).tolist())
    adj: dict[int, set[int]] = {nid: set() for nid in node_ids}
    for u, v in zip(edges[src_col], edges[dst_col]):
        if pd.isna(u) or pd.isna(v):
            continue
        ui = int(u)
        vi = int(v)
        if ui in adj and vi in adj:
            adj[ui].add(vi)
            adj[vi].add(ui)
    return adj


def _k_hop_neighbors(adj: dict[int, set[int]], node_id: int, hops: int) -> list[int]:
    seen = {node_id}
    q: deque[tuple[int, int]] = deque([(node_id, 0)])
    out: set[int] = set()
    while q:
        cur, depth = q.popleft()
        if depth >= hops:
            continue
        for nxt in adj.get(cur, set()):
            if nxt in seen:
                continue
            seen.add(nxt)
            out.add(nxt)
            q.append((nxt, depth + 1))
    return list(out)


def _spatial_knn_neighbors(nodes: pd.DataFrame, k: int) -> dict[int, list[int]]:
    x = nodes["x"].to_numpy(dtype=float)
    y = nodes["y"].to_numpy(dtype=float)
    ids = nodes["node_id"].astype(int).to_numpy()
    n = len(nodes)
    neighbor_map: dict[int, list[int]] = {}
    for i in range(n):
        dx = x - x[i]
        dy = y - y[i]
        d2 = dx * dx + dy * dy
        order = np.argpartition(d2, kth=min(k, n - 1))[: min(k + 1, n)]
        order = [j for j in order.tolist() if j != i]
        order.sort(key=lambda j: d2[j])
        neighbor_map[int(ids[i])] = [int(ids[j]) for j in order[:k]]
    return neighbor_map


def _choose_neighbor_mode(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    cfg: Model1Config,
) -> tuple[str, dict[int, list[int]]]:
    src_col, dst_col = _detect_endpoint_cols(edges)
    if cfg.neighborhood_mode == "spatial":
        if not {"x", "y"}.issubset(nodes.columns):
            raise ValueError("spatial neighborhood mode requires x and y columns on nodes")
        return "spatial", _spatial_knn_neighbors(nodes, cfg.spatial_k)

    adj = _adjacency_map(nodes, edges, src_col, dst_col)
    mean_degree = float(np.mean([len(v) for v in adj.values()])) if adj else 0.0
    if mean_degree < cfg.graph_min_mean_degree and {"x", "y"}.issubset(nodes.columns):
        return "spatial_fallback", _spatial_knn_neighbors(nodes, cfg.spatial_k)

    neighbor_map = {
        int(nid): _k_hop_neighbors(adj, int(nid), cfg.graph_hops)
        for nid in nodes["node_id"].astype(int).tolist()
    }
    return "graph", neighbor_map


def engineer_node_features(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    water: pd.DataFrame,
    cfg: Model1Config,
) -> tuple[pd.DataFrame, dict[str, object]]:
    out = nodes.copy()
    out["node_id"] = out["node_id"].astype(int)

    neighbor_mode_used, neighbor_map = _choose_neighbor_mode(out, edges, cfg)
    z_map = out.set_index("node_id")["z"].astype(float).to_dict()
    global_low_threshold = float(out["z"].astype(float).quantile(cfg.lowland_global_percentile))

    src_col, dst_col = _detect_endpoint_cols(edges)
    edge_slope = edges.copy()
    edge_slope["slope_abs"] = edge_slope["slope"].astype(float).abs() if "slope" in edge_slope.columns else np.nan
    node_slope_map: dict[int, list[float]] = defaultdict(list)
    for u, v, s in zip(edge_slope[src_col], edge_slope[dst_col], edge_slope["slope_abs"]):
        if pd.isna(u) or pd.isna(v) or pd.isna(s):
            continue
        ui = int(u)
        vi = int(v)
        node_slope_map[ui].append(float(s))
        node_slope_map[vi].append(float(s))

    local_med = []
    local_rel_lowness = []
    local_pct = []
    depression_frac_higher = []
    depression_delta = []
    neighborhood_low_density = []
    slope_proxy = []

    for nid, z in zip(out["node_id"], out["z"].astype(float)):
        neighbors = neighbor_map.get(int(nid), [])
        neigh_z = [z_map[n] for n in neighbors if n in z_map and pd.notna(z_map[n])]
        if not neigh_z:
            neigh_z = [float(z)]
        arr = np.asarray(neigh_z, dtype=float)
        med = float(np.median(arr))
        local_med.append(med)
        local_rel_lowness.append(med - float(z))
        local_pct.append(float((arr <= float(z)).mean()))
        frac_higher = float((arr > float(z)).mean())
        depression_frac_higher.append(frac_higher)
        depression_delta.append(med - float(z))
        neighborhood_low_density.append(float((arr <= global_low_threshold).mean()))

        slopes = node_slope_map.get(int(nid), [])
        slope_proxy.append(float(np.median(slopes)) if slopes else np.nan)

    out["elevation_raw"] = out["z"].astype(float)
    out["local_neighborhood_median_z"] = local_med
    out["local_relative_lowness"] = local_rel_lowness
    out["local_elevation_percentile"] = local_pct
    out["depression_fraction_higher_neighbors"] = depression_frac_higher
    out["depression_delta_from_median"] = depression_delta
    out["neighborhood_low_elevation_density"] = neighborhood_low_density
    out["slope_proxy"] = pd.Series(slope_proxy).fillna(pd.Series(slope_proxy).median())

    out["depression_proxy"] = (
        out["depression_fraction_higher_neighbors"].clip(lower=0, upper=1)
        * out["depression_delta_from_median"].clip(lower=0)
    )
    out["depression_flag"] = (
        (out["depression_fraction_higher_neighbors"] >= cfg.depression_neighbor_fraction_threshold)
        & (out["depression_delta_from_median"] >= cfg.depression_delta_threshold_m)
    ).astype(int)

    node_geoms = _infer_point_geometries(out)
    water_geoms = parse_geometry_series(water["geometry"])
    water_types = water.apply(_normalize_water_type, axis=1).tolist()
    water_distances, nearest_types = nearest_geometry_info(node_geoms, water_geoms, water_types)
    out["distance_to_water"] = pd.Series(water_distances).fillna(cfg.water_distance_cap_m).clip(lower=0)
    out["nearest_water_type"] = nearest_types
    out["water_connectivity_flag"] = (out["distance_to_water"] <= cfg.water_connectivity_threshold_m).astype(int)
    out["water_proximity_score"] = inverse_distance_score(out["distance_to_water"], cfg.water_distance_cap_m)
    out["water_type_exposure_score"] = out["nearest_water_type"].map(cfg.water_type_exposure_map).fillna(
        cfg.water_type_exposure_map["unknown"]
    )

    # Node normalized features (all [0,1], where 1 means more susceptible).
    out["low_absolute_elevation_score"] = 1.0 - safe_normalize(out["elevation_raw"])
    out["local_relative_lowness_score"] = safe_normalize(out["local_relative_lowness"])
    out["low_local_percentile_score"] = 1.0 - out["local_elevation_percentile"].clip(0.0, 1.0)
    out["low_slope_score"] = 1.0 - safe_normalize(out["slope_proxy"].abs())
    out["depression_score"] = safe_normalize(out["depression_proxy"])
    out["neighborhood_lowland_score"] = out["neighborhood_low_elevation_density"].clip(0.0, 1.0)

    meta = {
        "neighborhood_mode_used": neighbor_mode_used,
        "global_low_elevation_threshold": global_low_threshold,
    }
    return out, meta


def engineer_edge_features(
    edges: pd.DataFrame,
    nodes_with_scores: pd.DataFrame,
    water: pd.DataFrame,
    cfg: Model1Config,
) -> pd.DataFrame:
    out = edges.copy()
    out["edge_id"] = out["edge_id"].astype(int)
    src_col, dst_col = _detect_endpoint_cols(out)

    node_scores = nodes_with_scores.set_index("node_id")["susceptibility_score"].to_dict()
    out["endpoint_susceptibility_u"] = out[src_col].map(node_scores).astype(float)
    out["endpoint_susceptibility_v"] = out[dst_col].map(node_scores).astype(float)
    out["endpoint_susceptibility_mean"] = (
        out[["endpoint_susceptibility_u", "endpoint_susceptibility_v"]].mean(axis=1).fillna(0.5)
    )
    out["endpoint_susceptibility_max"] = (
        out[["endpoint_susceptibility_u", "endpoint_susceptibility_v"]].max(axis=1).fillna(0.5)
    )

    if "z_min" not in out.columns:
        if "z_mean" in out.columns:
            out["z_min"] = out["z_mean"]
        else:
            out["z_min"] = np.nan
    if "z_mean" not in out.columns:
        out["z_mean"] = out["z_min"]
    if "slope" not in out.columns:
        out["slope"] = np.nan

    out["z_min"] = out["z_min"].astype(float).fillna(out["z_min"].astype(float).median())
    out["z_mean"] = out["z_mean"].astype(float).fillna(out["z_mean"].astype(float).median())
    out["slope"] = out["slope"].astype(float).fillna(out["slope"].astype(float).median())

    edge_geoms = _infer_edge_geometries(out)
    water_geoms = parse_geometry_series(water["geometry"])
    water_types = water.apply(_normalize_water_type, axis=1).tolist()
    edge_distances, _ = nearest_geometry_info(edge_geoms, water_geoms, water_types)
    out["distance_to_water_edge"] = pd.Series(edge_distances).fillna(cfg.water_distance_cap_m).clip(lower=0)

    out["water_proximity_edge_score"] = inverse_distance_score(out["distance_to_water_edge"], cfg.water_distance_cap_m)
    out["low_edge_elevation_score"] = 1.0 - safe_normalize(out["z_min"])
    out["low_slope_edge_score"] = 1.0 - safe_normalize(out["slope"].abs())
    out["low_clearance_proxy"] = 0.5 * out["low_edge_elevation_score"] + 0.5 * out["low_slope_edge_score"]
    return out


def apply_weighted_score(
    df: pd.DataFrame,
    score_features: list[str],
    weights: dict[str, float],
    contribution_prefix: str = "contrib_",
    output_col: str = "susceptibility_score",
) -> pd.DataFrame:
    out = df.copy()
    missing = [f for f in score_features if f not in out.columns]
    if missing:
        raise ValueError(f"Missing required score feature columns: {missing}")

    total = np.zeros(len(out), dtype=float)
    for feat in score_features:
        w = float(weights[feat])
        contrib_col = f"{contribution_prefix}{feat}"
        out[contrib_col] = out[feat].astype(float) * w
        total += out[contrib_col].to_numpy()
    out[output_col] = pd.Series(total, index=out.index).clip(0.0, 1.0)
    return out


def ablation_sensitivity(
    df: pd.DataFrame,
    score_features: list[str],
    weights: dict[str, float],
    score_col: str = "susceptibility_score",
) -> dict[str, float]:
    base = df[score_col].astype(float).to_numpy()
    out: dict[str, float] = {}
    for feat in score_features:
        w = float(weights[feat])
        if w >= 1.0:
            out[feat] = 0.0
            continue
        remain = [f for f in score_features if f != feat]
        no_feat = sum(float(weights[f]) * df[f].astype(float).to_numpy() for f in remain) / (1.0 - w)
        out[feat] = float(np.mean(np.abs(base - no_feat)))
    return out
