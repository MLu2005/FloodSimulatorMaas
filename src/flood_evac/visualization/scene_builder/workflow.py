from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from flood_evac.visualization.replay.bundle import ReplayBundle

from .schemas import (
    SceneBuildCapabilities,
    SceneManifest,
    SceneNodeBindingRecord,
    ScenePoint3D,
    SceneRoadBindingRecord,
)


@dataclass(frozen=True)
class SceneBundleInitResult:
    output_dir: Path
    scene_id: str
    manifest: SceneManifest


def initialize_scene_bundle_from_replay(
    bundle_dir: str | Path,
    *,
    output_root: str | Path = "outputs/scenes",
    scene_id: str | None = None,
    generator: str = "osm2world",
) -> SceneBundleInitResult:
    replay_bundle = ReplayBundle.load(bundle_dir)
    output_root = Path(output_root)

    resolved_scene_id = scene_id or f"{replay_bundle.scenario_id}_scene"
    output_dir = output_root / resolved_scene_id
    output_dir.mkdir(parents=True, exist_ok=True)

    geometry = _load_scene_geometry(replay_bundle)
    source_points = list(geometry["node_positions"].values())
    origin_x, origin_y = _scene_origin_from_points(source_points)

    road_bindings = _build_road_bindings(
        geometry["edges"],
        origin_x=origin_x,
        origin_y=origin_y,
    )
    node_bindings = _build_node_bindings(
        geometry["node_positions"],
        geometry["node_degree_by_id"],
        origin_x=origin_x,
        origin_y=origin_y,
    )

    manifest = SceneManifest(
        scene_protocol_version="0.1.0",
        scene_id=resolved_scene_id,
        generator=generator,
        source_crs=str(replay_bundle.manifest.get("coordinate_system", "projected_xy_meters")),
        scene_origin_x=origin_x,
        scene_origin_y=origin_y,
        road_binding_count=len(road_bindings),
        node_binding_count=len(node_bindings),
        capabilities=SceneBuildCapabilities(
            static_city_mesh=False,
            road_bindings=True,
            node_bindings=True,
            terrain_mesh=False,
            building_meshes=False,
            water_mesh=False,
            vegetation_mesh=False,
        ),
    )

    _write_json(output_dir / "scene_manifest.json", asdict(manifest))
    _write_json(output_dir / "road_bindings.json", [asdict(record) for record in road_bindings])
    _write_json(output_dir / "node_bindings.json", [asdict(record) for record in node_bindings])

    return SceneBundleInitResult(
        output_dir=output_dir,
        scene_id=resolved_scene_id,
        manifest=manifest,
    )


def _load_scene_geometry(replay_bundle: ReplayBundle) -> dict[str, Any]:
    native_scene_path = replay_bundle.root_dir / "native_scene.json"
    if native_scene_path.exists():
        with native_scene_path.open("r", encoding="utf-8") as handle:
            native_scene = json.load(handle)
        return _geometry_from_native_scene(native_scene)
    return _geometry_from_replay_bundle(replay_bundle)


def _geometry_from_native_scene(native_scene: dict[str, Any]) -> dict[str, Any]:
    node_positions: dict[int, tuple[float, float, float]] = {}
    node_degree_by_id: dict[int, int] = {}
    edges: list[dict[str, Any]] = []

    for node in native_scene.get("nodes", []):
        node_id = int(node["node_id"])
        node_positions[node_id] = (
            float(node["world_x"]),
            float(node.get("world_y", 0.0)),
            float(node["world_z"]),
        )
        node_degree_by_id[node_id] = 0

    for edge in native_scene.get("edges", []):
        from_node = int(edge["u"])
        to_node = int(edge["v"])
        node_degree_by_id[from_node] = int(node_degree_by_id.get(from_node, 0)) + 1
        node_degree_by_id[to_node] = int(node_degree_by_id.get(to_node, 0)) + 1
        edges.append(
            {
                "edge_id": int(edge["edge_id"]),
                "u": from_node,
                "v": to_node,
                "key": int(edge.get("key", 0)),
                "highway": edge.get("highway"),
                "lanes_est": float(edge.get("lanes_est", 1.0)),
                "start": (
                    float(edge["start_x"]),
                    float(edge.get("start_y", 0.0)),
                    float(edge["start_z"]),
                ),
                "end": (
                    float(edge["end_x"]),
                    float(edge.get("end_y", 0.0)),
                    float(edge["end_z"]),
                ),
            }
        )

    return {
        "node_positions": node_positions,
        "node_degree_by_id": node_degree_by_id,
        "edges": edges,
    }


def _geometry_from_replay_bundle(replay_bundle: ReplayBundle) -> dict[str, Any]:
    node_positions: dict[int, tuple[float, float, float]] = {}
    node_degree_by_id: dict[int, int] = {}
    for node in replay_bundle.load_network_nodes():
        node_id = int(node["node_id"])
        node_positions[node_id] = (
            float(node["x"]),
            0.0,
            float(node["y"]),
        )
        node_degree_by_id[node_id] = 0

    edges: list[dict[str, Any]] = []
    for edge in replay_bundle.load_network_edges():
        from_node = int(edge["u"])
        to_node = int(edge["v"])
        start = node_positions[from_node]
        end = node_positions[to_node]
        node_degree_by_id[from_node] = int(node_degree_by_id.get(from_node, 0)) + 1
        node_degree_by_id[to_node] = int(node_degree_by_id.get(to_node, 0)) + 1
        edges.append(
            {
                "edge_id": int(edge["edge_id"]),
                "u": from_node,
                "v": to_node,
                "key": int(edge.get("key", 0)),
                "highway": edge.get("highway"),
                "lanes_est": float(edge.get("lanes_est", 1.0)),
                "start": start,
                "end": end,
            }
        )

    return {
        "node_positions": node_positions,
        "node_degree_by_id": node_degree_by_id,
        "edges": edges,
    }


def _scene_origin_from_points(points: list[tuple[float, float, float]]) -> tuple[float, float]:
    if not points:
        return (0.0, 0.0)
    min_x = min(point[0] for point in points)
    max_x = max(point[0] for point in points)
    min_z = min(point[2] for point in points)
    max_z = max(point[2] for point in points)
    return ((min_x + max_x) * 0.5, (min_z + max_z) * 0.5)


def _build_road_bindings(
    edges: list[dict[str, Any]],
    *,
    origin_x: float,
    origin_y: float,
) -> list[SceneRoadBindingRecord]:
    bindings: list[SceneRoadBindingRecord] = []
    for edge in edges:
        lane_count = max(1.0, float(edge.get("lanes_est", 1.0)))
        bindings.append(
            SceneRoadBindingRecord(
                edge_id=int(edge["edge_id"]),
                anchor_id=f"edge_{int(edge['edge_id'])}",
                road_class=str(edge.get("highway")) if edge.get("highway") is not None else None,
                lane_count_visual=lane_count,
                click_radius_m=max(6.5, lane_count * 3.6),
                centerline=[
                    _rebase_point(edge["start"], origin_x=origin_x, origin_y=origin_y),
                    _rebase_point(edge["end"], origin_x=origin_x, origin_y=origin_y),
                ],
            )
        )
    return bindings


def _build_node_bindings(
    node_positions: dict[int, tuple[float, float, float]],
    node_degree_by_id: dict[int, int],
    *,
    origin_x: float,
    origin_y: float,
) -> list[SceneNodeBindingRecord]:
    bindings: list[SceneNodeBindingRecord] = []
    for node_id in sorted(node_positions):
        degree = int(node_degree_by_id.get(node_id, 0))
        bindings.append(
            SceneNodeBindingRecord(
                node_id=node_id,
                anchor_id=f"node_{node_id}",
                position=_rebase_point(node_positions[node_id], origin_x=origin_x, origin_y=origin_y),
                intersection_radius_m=max(4.0, 2.0 + degree * 0.75),
            )
        )
    return bindings


def _rebase_point(
    point: tuple[float, float, float],
    *,
    origin_x: float,
    origin_y: float,
) -> ScenePoint3D:
    return ScenePoint3D(
        x=float(point[0]) - origin_x,
        y=float(point[1]),
        z=float(point[2]) - origin_y,
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
