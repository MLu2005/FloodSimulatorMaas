from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pyproj import Transformer


# writer: Omar
def _latlon_transformer(source_crs: str) -> Transformer:
    return Transformer.from_crs(source_crs, "EPSG:4326", always_xy=True)


# writer: Omar
def to_latlon_point(source_x: float, source_y: float, transformer: Transformer) -> dict:
    longitude, latitude = transformer.transform(source_x, source_y)
    return {
        "latitude": latitude,
        "longitude": longitude,
    }


# writer: Omar
def interpolate(points: list[dict], progress: float) -> dict:
    if not points:
        return {"latitude": None, "longitude": None}
    if len(points) == 1:
        return points[0]

    progress = max(0.0, min(1.0, progress))
    segment = progress * (len(points) - 1)
    i = min(int(segment), len(points) - 2)
    t = segment - i

    a = points[i]
    b = points[i + 1]
    return {
        "latitude": a["latitude"] + (b["latitude"] - a["latitude"]) * t,
        "longitude": a["longitude"] + (b["longitude"] - a["longitude"]) * t,
    }


# writer: Omar
def write_godot_json(payload: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))
    return path


# writer: Omar
def write_network_godot_json(graph, path: Path, source_crs: str = "EPSG:32631") -> dict:
    transformer = _latlon_transformer(source_crs)
    raw_nodes = {}

    for node_id, attrs in graph.nodes(data=True):
        source_x = attrs.get("x")
        source_y = attrs.get("y")

        if source_x is None or source_y is None:
            geom = attrs.get("geometry")
            if geom is not None:
                source_x = geom.x
                source_y = geom.y

        if source_x is None or source_y is None:
            raise ValueError(f"Node {node_id} has no x/y or point geometry coordinates")

        raw_nodes[int(node_id)] = (float(source_x), float(source_y))

    nodes = {
        str(node_id): to_latlon_point(x, y, transformer)
        for node_id, (x, y) in raw_nodes.items()
    }

    edges = []
    for u, v, key, attrs in graph.edges(keys=True, data=True):
        geom = attrs.get("geometry")

        if geom is not None and hasattr(geom, "coords"):
            points = [
                to_latlon_point(float(coord[0]), float(coord[1]), transformer)
                for coord in geom.coords
            ]
        else:
            points = [nodes[str(u)], nodes[str(v)]]

        edges.append({
            "u": int(u),
            "v": int(v),
            "key": int(key),
            "length_m": None if attrs.get("length_m") is None else float(attrs.get("length_m")),
            "points": points,
        })

    payload = {
        "schema_version": 2,
        "coordinate_system": {
            "type": "geographic",
            "crs": "EPSG:4326",
            "source_crs": source_crs,
            "units": "decimal_degrees",
        },
        "nodes": nodes,
        "edges": edges,
    }
    write_godot_json(payload, path)
    return payload


# writer: Omar
def _edge_lookup(network_payload: dict) -> dict[tuple[int, int, int], dict]:
    return {
        (int(edge["u"]), int(edge["v"]), int(edge["key"])): edge
        for edge in network_payload.get("edges", [])
    }


# writer: Omar
def _agent_point(agent: dict, network_payload: dict, edges_by_key: dict[tuple[int, int, int], dict]) -> dict:
    nodes = network_payload.get("nodes", {})
    edge_ref = agent.get("edge")

    if edge_ref is not None and agent.get("progress") is not None:
        key = (int(edge_ref["u"]), int(edge_ref["v"]), int(edge_ref["key"]))
        edge = edges_by_key.get(key)
        if edge is not None:
            points = edge.get("points", [])
            point = interpolate(points, float(agent["progress"]))
            return point

    node_id = agent.get("node_id")
    if node_id is not None and str(node_id) in nodes:
        return nodes[str(node_id)]

    return {"latitude": None, "longitude": None}

# Written by Alexander
def _ambulance_point(ambulance: dict, network_payload: dict, edges_by_key: dict[tuple[int, int, int], dict]) -> dict:
    """Convert ambulance position to lat/lon"""
    nodes = network_payload.get("nodes", {})
    
    node_id = ambulance.get("node_id")
    if node_id is not None and str(node_id) in nodes:
        return nodes[str(node_id)]
    
    return {"latitude": None, "longitude": None}
# End of Written by Alexander

# contributor: Omar
def write_agent_positions_godot_json(frames: list[dict], network_payload: dict, path: Path) -> Path:
    edges_by_key = _edge_lookup(network_payload)
    converted_frames = []

    for frame in frames:
        agents = []
        for agent in frame.get("agents", []):
            point = _agent_point(agent, network_payload, edges_by_key)
            agents.append({
                **agent,
                "latitude": point["latitude"],
                "longitude": point["longitude"],
            })
        
        # Written by Alexander - Include ambulance positions in frames
        ambulances = []
        for ambulance in frame.get("ambulances", []):
            point = _ambulance_point(ambulance, network_payload, edges_by_key)
            ambulances.append({
                **ambulance,
                "latitude": point["latitude"],
                "longitude": point["longitude"],
            })
        # End of Written by Alexander
        
        converted_frames.append({
            **frame,
            "agents": agents,
            # Written by Alexander
            "ambulances": ambulances,
            # End of Written by Alexander
        })

    return write_godot_json({
        "schema_version": 2,
        "coordinate_system": network_payload.get("coordinate_system"),
        "frames": converted_frames,
    }, path)
