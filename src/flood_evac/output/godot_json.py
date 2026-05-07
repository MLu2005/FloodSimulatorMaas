from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any


def to_godot_point(source_x: float, source_y: float, origin_x: float, origin_y: float, scale: float) -> dict:
    return {
        "x": (source_x - origin_x) * scale,
        "y": 0.0,
        "z": -(source_y - origin_y) * scale,
    }


def interpolate(points: list[dict], progress: float) -> dict:
    if not points:
        return {"x": 0.0, "y": 0.0, "z": 0.0}
    if len(points) == 1:
        return points[0]

    progress = max(0.0, min(1.0, progress))
    segment = progress * (len(points) - 1)
    i = min(int(segment), len(points) - 2)
    t = segment - i

    a = points[i]
    b = points[i + 1]
    return {
        "x": a["x"] + (b["x"] - a["x"]) * t,
        "y": 0.0,
        "z": a["z"] + (b["z"] - a["z"]) * t,
    }


def rotation_y_between(a: dict, b: dict) -> float:
    dx = b["x"] - a["x"]
    dz = b["z"] - a["z"]
    return math.atan2(dx, dz)


def write_godot_json(payload: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2))
    return path


def write_network_godot_json(graph, path: Path, scale: float = 0.1) -> dict:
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

    origin_x = min(x for x, _ in raw_nodes.values())
    origin_y = min(y for _, y in raw_nodes.values())

    nodes = {
        str(node_id): to_godot_point(x, y, origin_x, origin_y, scale)
        for node_id, (x, y) in raw_nodes.items()
    }

    edges = []
    for u, v, key, attrs in graph.edges(keys=True, data=True):
        geom = attrs.get("geometry")

        if geom is not None and hasattr(geom, "coords"):
            points = [
                to_godot_point(float(coord[0]), float(coord[1]), origin_x, origin_y, scale)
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
        "schema_version": 1,
        "coordinate_system": {
            "godot_axes": {"x": "east", "y": "up", "z": "south"},
            "origin": {"source_x": origin_x, "source_y": origin_y},
            "scale": scale,
        },
        "nodes": nodes,
        "edges": edges,
    }
    write_godot_json(payload, path)
    return payload


def _edge_lookup(network_payload: dict) -> dict[tuple[int, int, int], dict]:
    return {
        (int(edge["u"]), int(edge["v"]), int(edge["key"])): edge
        for edge in network_payload.get("edges", [])
    }


def _agent_point(agent: dict, network_payload: dict, edges_by_key: dict[tuple[int, int, int], dict]) -> tuple[dict, float]:
    nodes = network_payload.get("nodes", {})
    edge_ref = agent.get("edge")

    if edge_ref is not None and agent.get("progress") is not None:
        key = (int(edge_ref["u"]), int(edge_ref["v"]), int(edge_ref["key"]))
        edge = edges_by_key.get(key)
        if edge is not None:
            points = edge.get("points", [])
            point = interpolate(points, float(agent["progress"]))
            rotation_y = rotation_y_between(points[0], points[-1]) if len(points) > 1 else 0.0
            return point, rotation_y

    node_id = agent.get("node_id")
    if node_id is not None and str(node_id) in nodes:
        return nodes[str(node_id)], 0.0

    return {"x": 0.0, "y": 0.0, "z": 0.0}, 0.0


def write_agent_positions_godot_json(frames: list[dict], network_payload: dict, path: Path) -> Path:
    edges_by_key = _edge_lookup(network_payload)
    converted_frames = []

    for frame in frames:
        agents = []
        for agent in frame.get("agents", []):
            point, rotation_y = _agent_point(agent, network_payload, edges_by_key)
            agents.append({
                **agent,
                "x": point["x"],
                "y": point["y"],
                "z": point["z"],
                "rotation_y": rotation_y,
            })

        converted_frames.append({
            **frame,
            "agents": agents,
        })

    return write_godot_json({
        "schema_version": 1,
        "frames": converted_frames,
    }, path)
