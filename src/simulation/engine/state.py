from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any

@dataclass(frozen=True)
class BusSnapshot:
    bus_id: str
    route_id: str | None = None
    trip_id: str | None = None
    lat: float | None = None
    lon: float | None = None
    next_stop_id: str | None = None
    delay_s: float = 0.0
    occupancy: int = 0

@dataclass(frozen=True)
class SimState:
    tick: int
    status: str
    buses: list[BusSnapshot] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
