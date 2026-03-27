"""
Hazard-specific runtime road state

This module tracks the physical damage to the road network. `EdgeState` holds 
the real-time speed and capacity multipliers for a specific road, and `NetworkState` 
aggregates all the damaged roads together

When the engine processes a flood event, it calls `apply_event()` here. Later, 
the routing engine queries `get_edge_state()` on the fly when deciding if a 
road is safe to drive on
"""
from dataclasses import dataclass

from flood_evac.config.models import FloodEvent, ImpactType


@dataclass
class EdgeState:
    """
    How badly a single road is damaged right now

    By default (baseline), everything is fine: multipliers are 1.0 and it's not closed
    Once a flood hits, these values get crushed down to limit or block traffic
    """

    speed_multiplier: float = 1.0
    capacity_multiplier: float = 1.0
    is_closed: bool = False


class NetworkState:
    """
    The live tracking system for flooded roads

    Instead of mutating the base NetworkX graph every time a flood happens 
    (which would be incredibly slow), we just log the damage here. The routers 
    are responsible for pulling from this state when they calculate travel times
    """

    def __init__(self) -> None:
        self._edge_states: dict[int, EdgeState] = {}

    def apply_event(self, event: FloodEvent) -> None:
        """
        Smash a road with a flood event

        Note that in v1, floods are permanent. Once a road goes down, it 
        stays down for the rest of the simulation. If multiple events hit the 
        same road, the newest one simply overwrites the old one

        Args:
            event: The flood event to apply. Can close the road, slow it down, 
                   or reduce its capacity
        """
        state = self._edge_states.setdefault(event.edge_id, EdgeState())
        if event.impact == ImpactType.CLOSED:
            state.is_closed = True
        elif event.impact == ImpactType.SPEED_REDUCTION:
            state.speed_multiplier = event.factor
        elif event.impact == ImpactType.CAPACITY_REDUCTION:
            state.capacity_multiplier = event.factor

    def get_edge_state(self, edge_id: int) -> EdgeState:
        """
        Check how a specific edge is doing

        If we've never recorded any flood damage for this `edge_id`, we just 
        return a perfectly healthy baseline `EdgeState()`. This saves the caller 
        from having to catch KeyErrors all over the place
        """
        return self._edge_states.get(edge_id, EdgeState())
