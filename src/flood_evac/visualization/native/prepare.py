from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from flood_evac.visualization.native.schemas import (
    NativeEdgeRecord,
    NativeNodeRecord,
    NativeScene,
    NativeWorldBounds,
)
from flood_evac.visualization.native.transform import WorldTransform, WorldTransformConfig
from flood_evac.visualization.replay.bundle import ReplayBundle


def build_native_scene(
    bundle: ReplayBundle,
    *,
    transform_config: WorldTransformConfig | None = None,
) -> NativeScene:
    node_records = bundle.load_network_nodes()
    edge_records = bundle.load_network_edges()

    projected_points = [
        (float(node["x"]), float(node["y"]))
        for node in node_records
    ]
    transform = WorldTransform.from_projected_points(
        projected_points,
        config=transform_config,
    )

    native_nodes = []
    for node in node_records:
        world_x, world_y, world_z = transform.to_world(float(node["x"]), float(node["y"]))
        native_nodes.append(
            NativeNodeRecord(
                node_id=int(node["node_id"]),
                world_x=world_x,
                world_y=world_y,
                world_z=world_z,
            )
        )

    node_by_id = {node.node_id: node for node in native_nodes}
    native_edges = []
    for edge in edge_records:
        start = node_by_id[int(edge["u"])]
        end = node_by_id[int(edge["v"])]
        native_edges.append(
            NativeEdgeRecord(
                edge_id=int(edge["edge_id"]),
                u=int(edge["u"]),
                v=int(edge["v"]),
                key=int(edge["key"]),
                start_x=start.world_x,
                start_y=start.world_y,
                start_z=start.world_z,
                end_x=end.world_x,
                end_y=end.world_y,
                end_z=end.world_z,
                length_m=float(edge["length_m"]),
                ff_time_sec=float(edge["ff_time_sec"]),
                speed_kph=float(edge["speed_kph"]),
                lanes_est=float(edge["lanes_est"]),
                capacity_veh_per_hour=float(edge["capacity_veh_per_hour"]),
                highway=edge.get("highway"),
            )
        )

    bounds = transform.bounds
    return NativeScene(
        scenario_id=bundle.scenario_id,
        coordinate_system="native_world_xz",
        transform=transform.config_dict(),
        bounds=NativeWorldBounds(
            min_x=float(bounds["min_x"]),
            max_x=float(bounds["max_x"]),
            min_z=float(bounds["min_z"]),
            max_z=float(bounds["max_z"]),
            width=float(bounds["width"]),
            depth=float(bounds["depth"]),
        ),
        nodes=native_nodes,
        edges=native_edges,
    )


def export_native_scene(scene: NativeScene, output_path: str | Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(asdict(scene), handle, indent=2)
    return output_path


def prepare_native_scene_from_bundle(
    bundle_dir: str | Path,
    *,
    output_path: str | Path | None = None,
    transform_config: WorldTransformConfig | None = None,
) -> Path:
    bundle = ReplayBundle.load(bundle_dir)
    scene = build_native_scene(bundle, transform_config=transform_config)
    if output_path is None:
        output_path = Path(bundle_dir) / "native_scene.json"
    return export_native_scene(scene, output_path)
