"""Exit-boundary realism audit for evacuation scenarios.

The audit is intentionally simulation-free. It checks whether configured exits
and candidate exits are plausible boundary/corridor nodes in the road graph,
outside the relevant evacuated/flood areas, and not artificial local dead ends.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import pandas as pd
import yaml
from shapely.geometry import Point
from shapely.ops import unary_union

from flood_evac.config.loader import ScenarioLoader


DEFAULT_SCENARIO = Path("scenarios/maastricht_2021_validation.yaml")
DEFAULT_CORRIDORS = Path("data/reference/maastricht_exit_corridors.yaml")
DEFAULT_EMERGENCY_ZONES = Path("data/reference/sources/shapefiles/Map_Noodverordeningen.zip")
DEFAULT_FLOOD_EXTENT = Path("data/reference/sources/shapefiles/Maas_floodextent_v2.zip")
DEFAULT_STUDY_AREA = Path("data/core/study_area.geojson")
DEFAULT_OUTPUT_DIR = Path("results/validation/exit_audit")
DEFAULT_GRAPH_CRS = "EPSG:32631"

HIGHWAY_SCORES = {
    "motorway": 8,
    "motorway_link": 7,
    "trunk": 7,
    "trunk_link": 6,
    "primary": 6,
    "primary_link": 5,
    "secondary": 5,
    "secondary_link": 4,
    "tertiary": 4,
    "tertiary_link": 3,
    "unclassified": 3,
    "residential": 2,
    "service": 1,
    "living_street": 1,
}


@dataclass(frozen=True)
class AuditPaths:
    scenario: Path = DEFAULT_SCENARIO
    corridors: Path = DEFAULT_CORRIDORS
    emergency_zones: Path = DEFAULT_EMERGENCY_ZONES
    flood_extent: Path = DEFAULT_FLOOD_EXTENT
    study_area: Path = DEFAULT_STUDY_AREA
    output_dir: Path = DEFAULT_OUTPUT_DIR
    graph_crs: str = DEFAULT_GRAPH_CRS


def audit_exits(paths: AuditPaths = AuditPaths(), *, boundary_buffer_m: float = 750.0) -> dict[str, str]:
    """Run the exit-boundary audit and write CSV/JSON/Markdown outputs."""
    config = ScenarioLoader.load(paths.scenario)
    nodes = pd.read_parquet(config.network.nodes_path)
    edges = pd.read_parquet(config.network.edges_path)
    origins = _scenario_origin_ids(config)
    corridors = _read_yaml(paths.corridors) if paths.corridors.exists() else {"corridors": []}

    node_gdf = _node_geodataframe(nodes, paths.graph_crs)
    study_area = _read_polygon(paths.study_area, paths.graph_crs)
    emergency_area = _read_emergency_area(paths.emergency_zones, paths.graph_crs)
    flood_area = _read_polygon(paths.flood_extent, paths.graph_crs)

    node_gdf = _add_spatial_fields(node_gdf, study_area, emergency_area, flood_area)
    node_metrics = _node_metrics(node_gdf, edges)
    graph = _build_shortest_path_graph(nodes, edges)
    length_maps = _precompute_origin_lengths(graph, origins, weight="length_m")
    time_maps = _precompute_origin_lengths(graph, origins, weight="ff_time_sec")

    current_exits = _audit_current_exits(
        exit_ids=[int(node_id) for node_id in config.network.exit_node_ids],
        origins=origins,
        node_metrics=node_metrics,
        graph=graph,
        length_maps=length_maps,
        time_maps=time_maps,
    )
    origin_distances = _origin_exit_distances(
        origins=origins,
        exits=[int(node_id) for node_id in config.network.exit_node_ids],
        length_maps=length_maps,
        time_maps=time_maps,
    )
    boundary_candidates = _boundary_candidates(
        node_metrics=node_metrics,
        boundary_buffer_m=boundary_buffer_m,
        origins=origins,
        length_maps=length_maps,
        time_maps=time_maps,
    )
    corridor_candidates = _corridor_candidates(
        corridors=corridors.get("corridors", []),
        node_metrics=node_metrics,
        origins=origins,
        length_maps=length_maps,
        time_maps=time_maps,
    )
    summary = _summary_payload(
        scenario=paths.scenario,
        graph_crs=paths.graph_crs,
        origins=origins,
        current_exits=current_exits,
        origin_distances=origin_distances,
        boundary_candidates=boundary_candidates,
        corridor_candidates=corridor_candidates,
        corridors=corridors,
    )

    paths.output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "current_exits_csv": str(_write_csv(current_exits, paths.output_dir / "current_exits.csv")),
        "origin_exit_distances_csv": str(_write_csv(origin_distances, paths.output_dir / "origin_exit_distances.csv")),
        "candidate_boundary_exits_csv": str(_write_csv(boundary_candidates, paths.output_dir / "candidate_boundary_exits.csv")),
        "candidate_corridor_exits_csv": str(_write_csv(corridor_candidates, paths.output_dir / "candidate_corridor_exits.csv")),
        "summary_json": str(_write_json(summary, paths.output_dir / "exit_audit_summary.json")),
    }
    outputs["report_md"] = str(_write_report(summary, paths.output_dir / "exit_audit_report.md"))
    return outputs


def _scenario_origin_ids(config) -> list[int]:
    origins = [int(entry.origin_node_id) for entry in config.demand.entries]
    for group in config.demand.generated:
        if group.mode == "weighted_nodes":
            origins.extend(int(origin.node_id) for origin in group.origins)
        elif isinstance(group.candidate_nodes, list):
            origins.extend(int(node_id) for node_id in group.candidate_nodes)
    return sorted(set(origins))


def _read_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def _node_geodataframe(nodes: pd.DataFrame, crs: str) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(
        nodes.copy(),
        geometry=gpd.points_from_xy(nodes["x"], nodes["y"]),
        crs=crs,
    )


def _read_polygon(path: Path, target_crs: str):
    if not path.exists():
        return None
    gdf = gpd.read_file(path)
    if gdf.empty:
        return None
    if gdf.crs is None:
        gdf = gdf.set_crs(target_crs)
    return unary_union(gdf.to_crs(target_crs).geometry)


def _read_emergency_area(path: Path, target_crs: str):
    if not path.exists():
        return None
    gdf = gpd.read_file(path)
    if gdf.empty:
        return None
    if "Name" in gdf.columns:
        gdf = gdf[gdf["Name"].astype(str).str.contains("Randwyck", case=False, na=False)]
    if "Status" in gdf.columns:
        gdf = gdf[gdf["Status"].astype(str).str.contains("Evacuated", case=False, na=False)]
    if gdf.empty:
        return None
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    return unary_union(gdf.to_crs(target_crs).geometry)


def _add_spatial_fields(node_gdf, study_area, emergency_area, flood_area):
    df = node_gdf.copy()
    bounds = df.total_bounds
    min_x, min_y, max_x, max_y = bounds
    width = max_x - min_x
    height = max_y - min_y
    df["relative_x"] = (df.geometry.x - min_x) / width if width else 0.0
    df["relative_y"] = (df.geometry.y - min_y) / height if height else 0.0
    df["boundary_side"] = [
        _boundary_side(rx, ry)
        for rx, ry in zip(df["relative_x"], df["relative_y"], strict=False)
    ]

    if study_area is not None:
        df["inside_study_area"] = df.geometry.within(study_area)
        df["distance_to_study_boundary_m"] = df.geometry.distance(study_area.boundary)
    else:
        df["inside_study_area"] = True
        df["distance_to_study_boundary_m"] = _bbox_boundary_distance(df, min_x, min_y, max_x, max_y)

    if emergency_area is not None:
        df["inside_emergency_area"] = df.geometry.within(emergency_area)
        df["distance_to_emergency_boundary_m"] = df.geometry.distance(emergency_area.boundary)
    else:
        df["inside_emergency_area"] = False
        df["distance_to_emergency_boundary_m"] = None

    if flood_area is not None:
        df["inside_flood_extent"] = df.geometry.within(flood_area)
        df["distance_to_flood_extent_m"] = df.geometry.distance(flood_area)
    else:
        df["inside_flood_extent"] = False
        df["distance_to_flood_extent_m"] = None
    return df


def _bbox_boundary_distance(df, min_x, min_y, max_x, max_y):
    return df.geometry.apply(
        lambda point: min(point.x - min_x, max_x - point.x, point.y - min_y, max_y - point.y)
    )


def _boundary_side(relative_x: float, relative_y: float) -> str:
    west = relative_x <= 0.20
    east = relative_x >= 0.80
    south = relative_y <= 0.20
    north = relative_y >= 0.80
    if north and west:
        return "north_west"
    if north and east:
        return "north_east"
    if south and west:
        return "south_west"
    if south and east:
        return "south_east"
    if north:
        return "north"
    if south:
        return "south"
    if west:
        return "west"
    if east:
        return "east"
    return "interior"


def _node_metrics(node_gdf: gpd.GeoDataFrame, edges: pd.DataFrame) -> dict[int, dict[str, Any]]:
    metrics = {
        int(row.node_id): {
            "node_id": int(row.node_id),
            "x": float(row.x),
            "y": float(row.y),
            "node_class": getattr(row, "node_class", ""),
            "street_count": int(getattr(row, "street_count", 0) or 0),
            "is_major_intersection": bool(getattr(row, "is_major_intersection", False)),
            "inside_study_area": bool(row.inside_study_area),
            "inside_emergency_area": bool(row.inside_emergency_area),
            "inside_flood_extent": bool(row.inside_flood_extent),
            "distance_to_study_boundary_m": _safe_float(row.distance_to_study_boundary_m),
            "distance_to_emergency_boundary_m": _safe_float(row.distance_to_emergency_boundary_m),
            "distance_to_flood_extent_m": _safe_float(row.distance_to_flood_extent_m),
            "boundary_side": row.boundary_side,
            "relative_x": _safe_float(row.relative_x),
            "relative_y": _safe_float(row.relative_y),
            "incident_edge_count": 0,
            "incoming_edge_count": 0,
            "outgoing_edge_count": 0,
            "road_names": set(),
            "road_refs": set(),
            "highways": set(),
            "max_capacity_veh_per_hour": 0.0,
            "max_speed_kph": 0.0,
            "max_highway_score": 0,
            "incident_edge_ids": set(),
        }
        for row in node_gdf.itertuples(index=False)
    }

    for edge in edges.itertuples(index=False):
        u = int(edge.u)
        v = int(edge.v)
        edge_id = int(edge.edge_id)
        highway_values = _values(getattr(edge, "highway", ""))
        score = max((_highway_score(value) for value in highway_values), default=0)
        for node_id, direction in ((u, "outgoing_edge_count"), (v, "incoming_edge_count")):
            if node_id not in metrics:
                continue
            item = metrics[node_id]
            item["incident_edge_count"] += 1
            item[direction] += 1
            item["incident_edge_ids"].add(edge_id)
            item["road_names"].update(_values(getattr(edge, "name", "")))
            item["road_refs"].update(_values(getattr(edge, "ref", "")))
            item["highways"].update(highway_values)
            item["max_capacity_veh_per_hour"] = max(
                item["max_capacity_veh_per_hour"],
                _safe_float(getattr(edge, "capacity_veh_per_hour", 0.0)) or 0.0,
            )
            item["max_speed_kph"] = max(
                item["max_speed_kph"],
                _safe_float(getattr(edge, "speed_kph", 0.0)) or 0.0,
            )
            item["max_highway_score"] = max(item["max_highway_score"], score)

    for item in metrics.values():
        item["road_names"] = sorted(item["road_names"])
        item["road_refs"] = sorted(item["road_refs"])
        item["highways"] = sorted(item["highways"])
        item["incident_edge_ids"] = sorted(item["incident_edge_ids"])
        item["plausibility_flags"] = _plausibility_flags(item)
        item["plausibility_score"] = _plausibility_score(item)
    return metrics


def _values(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value if str(item) not in ("", "<NA>", "nan", "None")]
    text = str(value)
    if text in ("", "<NA>", "nan", "None"):
        return []
    return [text]


def _highway_score(value: str) -> int:
    return HIGHWAY_SCORES.get(str(value), 0)


def _plausibility_flags(item: dict[str, Any]) -> list[str]:
    flags = []
    if item["inside_emergency_area"]:
        flags.append("inside_emergency_area")
    if item["inside_flood_extent"]:
        flags.append("inside_observed_flood_extent")
    if item["incoming_edge_count"] == 0:
        flags.append("unreachable_no_incoming_edges")
    if item["outgoing_edge_count"] == 0:
        flags.append("dead_end_no_outgoing_edges")
    if item["max_highway_score"] < HIGHWAY_SCORES["tertiary"]:
        flags.append("minor_or_local_road")
    if item["distance_to_study_boundary_m"] is not None and item["distance_to_study_boundary_m"] > 1500:
        flags.append("far_from_graph_boundary")
    return flags


def _plausibility_score(item: dict[str, Any]) -> float:
    score = item["max_highway_score"] * 10.0
    score += min(item["max_capacity_veh_per_hour"], 3600.0) / 360.0
    score += 5.0 if item["is_major_intersection"] else 0.0
    distance = item["distance_to_study_boundary_m"]
    if distance is not None:
        score += max(0.0, 10.0 - distance / 150.0)
    score -= 20.0 * int(item["inside_emergency_area"])
    score -= 20.0 * int(item["inside_flood_extent"])
    score -= 15.0 * int(item["incoming_edge_count"] == 0)
    score -= 8.0 * int(item["outgoing_edge_count"] == 0)
    return round(score, 3)


def _build_shortest_path_graph(nodes: pd.DataFrame, edges: pd.DataFrame) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(int(node_id) for node_id in nodes["node_id"])
    for edge in edges.itertuples(index=False):
        u = int(edge.u)
        v = int(edge.v)
        length = float(edge.length)
        ff_time = float(getattr(edge, "ff_time_sec", length))
        existing = graph.get_edge_data(u, v)
        if existing is None or length < existing["length_m"]:
            graph.add_edge(u, v, length_m=length, ff_time_sec=ff_time)
    return graph


def _audit_current_exits(
    *,
    exit_ids: list[int],
    origins: list[int],
    node_metrics: dict[int, dict[str, Any]],
    graph: nx.DiGraph,
    length_maps: dict[int, dict[int, float]],
    time_maps: dict[int, dict[int, float]],
) -> list[dict[str, Any]]:
    rows = []
    closest_counts = _closest_exit_counts(origins, exit_ids, length_maps)
    for exit_id in exit_ids:
        item = dict(node_metrics.get(exit_id, {"node_id": exit_id}))
        item.update(_distance_summary(origins, exit_id, length_maps, time_maps))
        item["closest_origin_count"] = closest_counts.get(exit_id, 0)
        rows.append(_serializable_node_row(item))
    return rows


def _origin_exit_distances(
    *,
    origins: list[int],
    exits: list[int],
    length_maps: dict[int, dict[int, float]],
    time_maps: dict[int, dict[int, float]],
) -> list[dict[str, Any]]:
    rows = []
    for origin in origins:
        lengths = length_maps.get(origin, {})
        times = time_maps.get(origin, {})
        best_exit = None
        best_distance = None
        for exit_id in exits:
            distance = lengths.get(exit_id)
            time = times.get(exit_id)
            if distance is not None and (best_distance is None or distance < best_distance):
                best_exit = exit_id
                best_distance = distance
            rows.append({
                "origin_node": origin,
                "exit_node": exit_id,
                "network_distance_m": _round_or_empty(distance),
                "free_flow_time_sec": _round_or_empty(time),
            })
        for row in rows[-len(exits):]:
            row["is_closest_exit_by_distance"] = row["exit_node"] == best_exit
    return rows


def _boundary_candidates(
    *,
    node_metrics: dict[int, dict[str, Any]],
    boundary_buffer_m: float,
    origins: list[int],
    length_maps: dict[int, dict[int, float]],
    time_maps: dict[int, dict[int, float]],
) -> list[dict[str, Any]]:
    rows = []
    for item in node_metrics.values():
        if not _is_candidate_exit(item):
            continue
        distance = item.get("distance_to_study_boundary_m")
        if distance is None or distance > boundary_buffer_m:
            continue
        row = dict(item)
        row["candidate_type"] = "graph_boundary"
        row.update(_distance_summary(origins, int(item["node_id"]), length_maps, time_maps))
        rows.append(_serializable_node_row(row))
    rows.sort(key=lambda row: (row["boundary_side"], -float(row["plausibility_score"])))
    return _top_per_group(rows, "boundary_side", 12)


def _corridor_candidates(
    *,
    corridors: list[dict[str, Any]],
    node_metrics: dict[int, dict[str, Any]],
    origins: list[int],
    length_maps: dict[int, dict[int, float]],
    time_maps: dict[int, dict[int, float]],
) -> list[dict[str, Any]]:
    rows = []
    for corridor in corridors:
        corridor_id = corridor.get("id", "")
        for item in node_metrics.values():
            if not _is_candidate_exit(item):
                continue
            if not _matches_corridor(item, corridor):
                continue
            row = dict(item)
            row["candidate_type"] = "corridor"
            row["corridor_id"] = corridor_id
            row["corridor_label"] = corridor.get("label", "")
            row["corridor_role"] = corridor.get("role", "")
            row.update(_distance_summary(origins, int(item["node_id"]), length_maps, time_maps))
            rows.append(_serializable_node_row(row))
    rows.sort(key=lambda row: (row.get("corridor_id", ""), -float(row["plausibility_score"])))
    return _top_per_group(rows, "corridor_id", 10)


def _is_candidate_exit(item: dict[str, Any]) -> bool:
    if item.get("inside_emergency_area") or item.get("inside_flood_extent"):
        return False
    if item.get("incoming_edge_count", 0) == 0:
        return False
    if item.get("max_highway_score", 0) < HIGHWAY_SCORES["tertiary"]:
        return False
    return True


def _matches_corridor(item: dict[str, Any], corridor: dict[str, Any]) -> bool:
    names = " | ".join(item.get("road_names", []))
    refs = " | ".join(item.get("road_refs", []))
    for pattern in corridor.get("graph_name_patterns", []):
        if pattern.lower() in names.lower():
            return True
    for pattern in corridor.get("graph_ref_patterns", []):
        if pattern.lower() in refs.lower():
            return True
    sides = set(corridor.get("boundary_sides", []))
    return bool(sides and item.get("boundary_side") in sides)


def _distance_summary(
    origins: list[int],
    exit_id: int,
    length_maps: dict[int, dict[int, float]],
    time_maps: dict[int, dict[int, float]],
) -> dict[str, Any]:
    distances = []
    times = []
    for origin in origins:
        distance = length_maps.get(origin, {}).get(exit_id)
        time = time_maps.get(origin, {}).get(exit_id)
        if distance is not None:
            distances.append(distance)
        if time is not None:
            times.append(time)
    return {
        "reachable_origin_count": len(distances),
        "min_origin_distance_m": _round_or_empty(min(distances) if distances else None),
        "mean_origin_distance_m": _round_or_empty(sum(distances) / len(distances) if distances else None),
        "min_origin_ff_time_sec": _round_or_empty(min(times) if times else None),
        "mean_origin_ff_time_sec": _round_or_empty(sum(times) / len(times) if times else None),
    }


def _closest_exit_counts(
    origins: list[int],
    exits: list[int],
    length_maps: dict[int, dict[int, float]],
) -> dict[int, int]:
    counts = {exit_id: 0 for exit_id in exits}
    for origin in origins:
        lengths = length_maps.get(origin, {})
        reachable = [(exit_id, lengths.get(exit_id)) for exit_id in exits if lengths.get(exit_id) is not None]
        if not reachable:
            continue
        best_exit, _ = min(reachable, key=lambda item: item[1])
        counts[best_exit] += 1
    return counts


def _precompute_origin_lengths(
    graph: nx.DiGraph,
    origins: list[int],
    *,
    weight: str,
) -> dict[int, dict[int, float]]:
    return {
        origin: _single_source_lengths(graph, origin, weight=weight)
        for origin in origins
    }


def _single_source_lengths(graph: nx.DiGraph, origin: int, weight: str) -> dict[int, float]:
    try:
        return nx.single_source_dijkstra_path_length(graph, origin, weight=weight)
    except nx.NodeNotFound:
        return {}


def _top_per_group(rows: list[dict[str, Any]], group_key: str, limit: int) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(str(row.get(group_key, "")), []).append(row)
    selected = []
    for group_rows in grouped.values():
        selected.extend(group_rows[:limit])
    return selected


def _serializable_node_row(item: dict[str, Any]) -> dict[str, Any]:
    row = {
        "node_id": item.get("node_id"),
        "x": _round_or_empty(item.get("x")),
        "y": _round_or_empty(item.get("y")),
        "node_class": item.get("node_class", ""),
        "street_count": item.get("street_count", ""),
        "is_major_intersection": item.get("is_major_intersection", ""),
        "boundary_side": item.get("boundary_side", ""),
        "inside_study_area": item.get("inside_study_area", ""),
        "inside_emergency_area": item.get("inside_emergency_area", ""),
        "inside_flood_extent": item.get("inside_flood_extent", ""),
        "distance_to_study_boundary_m": _round_or_empty(item.get("distance_to_study_boundary_m")),
        "distance_to_emergency_boundary_m": _round_or_empty(item.get("distance_to_emergency_boundary_m")),
        "distance_to_flood_extent_m": _round_or_empty(item.get("distance_to_flood_extent_m")),
        "incident_edge_count": item.get("incident_edge_count", ""),
        "incoming_edge_count": item.get("incoming_edge_count", ""),
        "outgoing_edge_count": item.get("outgoing_edge_count", ""),
        "road_names": ";".join(item.get("road_names", [])),
        "road_refs": ";".join(item.get("road_refs", [])),
        "highways": ";".join(item.get("highways", [])),
        "max_capacity_veh_per_hour": _round_or_empty(item.get("max_capacity_veh_per_hour")),
        "max_speed_kph": _round_or_empty(item.get("max_speed_kph")),
        "max_highway_score": item.get("max_highway_score", ""),
        "plausibility_score": item.get("plausibility_score", ""),
        "plausibility_flags": ";".join(item.get("plausibility_flags", [])),
        "incident_edge_ids": ";".join(str(edge_id) for edge_id in item.get("incident_edge_ids", [])),
        "reachable_origin_count": item.get("reachable_origin_count", ""),
        "min_origin_distance_m": item.get("min_origin_distance_m", ""),
        "mean_origin_distance_m": item.get("mean_origin_distance_m", ""),
        "min_origin_ff_time_sec": item.get("min_origin_ff_time_sec", ""),
        "mean_origin_ff_time_sec": item.get("mean_origin_ff_time_sec", ""),
        "closest_origin_count": item.get("closest_origin_count", ""),
    }
    for key in ("candidate_type", "corridor_id", "corridor_label", "corridor_role"):
        if key in item:
            row[key] = item[key]
    return row


def _summary_payload(
    *,
    scenario: Path,
    graph_crs: str,
    origins: list[int],
    current_exits: list[dict[str, Any]],
    origin_distances: list[dict[str, Any]],
    boundary_candidates: list[dict[str, Any]],
    corridor_candidates: list[dict[str, Any]],
    corridors: dict[str, Any],
) -> dict[str, Any]:
    closest = {
        int(row["node_id"]): int(row.get("closest_origin_count") or 0)
        for row in current_exits
    }
    dominant_exit_share = max(closest.values()) / len(origins) if origins and closest else None
    warnings = []
    if len(current_exits) < 4:
        warnings.append("Current scenario has fewer than four exits; use as restricted-exit sensitivity, not final whole-city boundary.")
    if dominant_exit_share is not None and dominant_exit_share >= 0.75:
        warnings.append("Most validation origins prefer the same configured exit by shortest path.")
    for row in current_exits:
        flags = str(row.get("plausibility_flags", ""))
        if flags:
            warnings.append(f"Exit {row['node_id']} has plausibility flags: {flags}.")

    by_side: dict[str, int] = {}
    for row in boundary_candidates:
        side = str(row.get("boundary_side", "unknown"))
        by_side[side] = by_side.get(side, 0) + 1

    return {
        "scenario": str(scenario),
        "graph_crs": graph_crs,
        "origin_nodes": origins,
        "current_exit_count": len(current_exits),
        "current_exit_closest_origin_counts": closest,
        "dominant_current_exit_share": dominant_exit_share,
        "boundary_candidate_count": len(boundary_candidates),
        "boundary_candidates_by_side": by_side,
        "corridor_candidate_count": len(corridor_candidates),
        "corridor_ids": [corridor.get("id") for corridor in corridors.get("corridors", [])],
        "warnings": warnings,
        "interpretation": [
            "Exits are audited as graph-boundary/corridor nodes, not exact real destinations.",
            "Belgian-side nodes are allowed only when they are plausible boundary exits on usable corridors.",
            "Current two-exit results should be treated as restricted-exit sensitivity until expanded exits are tested.",
        ],
    }


def _write_csv(rows: list[dict[str, Any]], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return path
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _write_json(payload: dict[str, Any], path: Path) -> Path:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _write_report(summary: dict[str, Any], path: Path) -> Path:
    warnings = "\n".join(f"- {warning}" for warning in summary["warnings"]) or "- None"
    sides = "\n".join(
        f"- {side}: {count}"
        for side, count in sorted(summary["boundary_candidates_by_side"].items())
    ) or "- None"
    text = f"""# Exit Boundary Audit

Scenario: `{summary["scenario"]}`

Graph CRS: `{summary["graph_crs"]}`

## Current Exit Diagnosis

- Origin nodes audited: `{len(summary["origin_nodes"])}`
- Current exit count: `{summary["current_exit_count"]}`
- Dominant current-exit share: `{summary["dominant_current_exit_share"]}`

Warnings:

{warnings}

## Candidate Boundary Coverage

Candidate boundary exits by side:

{sides}

Corridor candidates found: `{summary["corridor_candidate_count"]}`

## Interpretation

- Exits should mean leaving the threatened/modelled area, not reaching exact household destinations.
- The current two-exit setup is useful as a restricted-exit sensitivity baseline.
- Whole-city Maastricht scenarios need distributed boundary exits, including cross-border graph boundary exits only when they sit on plausible roads.
"""
    path.write_text(text, encoding="utf-8")
    return path


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    return float(value)


def _round_or_empty(value: Any) -> str | float:
    number = _safe_float(value)
    if number is None:
        return ""
    return round(number, 3)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.analysis.exit_audit",
        description="Audit configured and candidate evacuation exits against graph/polygon realism.",
    )
    parser.add_argument("--scenario", default=str(DEFAULT_SCENARIO), help="Scenario YAML to audit")
    parser.add_argument("--corridors", default=str(DEFAULT_CORRIDORS), help="Exit corridor evidence YAML")
    parser.add_argument("--emergency-zones", default=str(DEFAULT_EMERGENCY_ZONES), help="Emergency ordinance shapefile zip")
    parser.add_argument("--flood-extent", default=str(DEFAULT_FLOOD_EXTENT), help="Observed flood extent shapefile zip")
    parser.add_argument("--study-area", default=str(DEFAULT_STUDY_AREA), help="Study area polygon")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory")
    parser.add_argument("--graph-crs", default=DEFAULT_GRAPH_CRS, help="CRS for graph node x/y coordinates")
    parser.add_argument("--boundary-buffer-m", type=float, default=750.0, help="Boundary distance threshold for candidate exits")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _build_parser()
    args = parser.parse_args(argv)
    outputs = audit_exits(
        AuditPaths(
            scenario=Path(args.scenario),
            corridors=Path(args.corridors),
            emergency_zones=Path(args.emergency_zones),
            flood_extent=Path(args.flood_extent),
            study_area=Path(args.study_area),
            output_dir=Path(args.output_dir),
            graph_crs=args.graph_crs,
        ),
        boundary_buffer_m=args.boundary_buffer_m,
    )
    print("Exit audit complete")
    for name, path in outputs.items():
        print(f"  {name}: {path}")


if __name__ == "__main__":
    main()
