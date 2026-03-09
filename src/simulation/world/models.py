from __future__ import annotations
from dataclasses import dataclass
from typing import Any

@dataclass(frozen=True)
class Stop:
    stop_id: str
    name: str
    lat: float
    lon: float
    graph_node: int | None = None

@dataclass(frozen=True)
class Building:
    building_id: str
    # na razie trzymamy geo jako dict (GeoJSON). Później przejdziemy na shapely.
    geometry: dict[str, Any]
    height_m: float | None = None
    population_est: int | None = None
    kind: str | None = None  # residential/office/other

@dataclass
class RoadGraph:
    # networkx graph (osmnx)
    graph: Any

@dataclass(frozen=True)
class Route:
    route_id: str
    short_name: str
    stop_ids: list[str]
    # path po grafie (na razie puste, wypełni router)
    path_nodes: list[int] | None = None
