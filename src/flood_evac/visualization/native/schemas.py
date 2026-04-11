from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class NativeWorldBounds:
    min_x: float
    max_x: float
    min_z: float
    max_z: float
    width: float
    depth: float


@dataclass
class NativeNodeRecord:
    node_id: int
    world_x: float
    world_y: float
    world_z: float


@dataclass
class NativeEdgeRecord:
    edge_id: int
    u: int
    v: int
    key: int
    start_x: float
    start_y: float
    start_z: float
    end_x: float
    end_y: float
    end_z: float
    length_m: float
    ff_time_sec: float
    speed_kph: float
    lanes_est: float
    capacity_veh_per_hour: float
    highway: str | None = None


@dataclass
class NativeScene:
    scenario_id: str
    coordinate_system: str
    transform: dict[str, float | bool]
    bounds: NativeWorldBounds
    nodes: list[NativeNodeRecord] = field(default_factory=list)
    edges: list[NativeEdgeRecord] = field(default_factory=list)
