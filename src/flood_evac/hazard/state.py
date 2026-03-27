"""
Runtime edge state for the flood evacuation simulation engine.

EdgeState tracks current flood impact on a single edge.
NetworkState aggregates EdgeState for all impacted edges, providing
apply_event() for the simulation kernel HAZARD phase and get_edge_state()
for the routing engine (pull-based: router reads this on each route computation).

Future improvement:
- Reversal events / edge recovery (floods are persistent in v1)
- Partial state snapshots per tick
"""
from dataclasses import dataclass

from flood_evac.config.models import FloodEvent, ImpactType


@dataclass
class EdgeState:
    """Current flood impact state of a single network edge.

    Baseline (no flood event fired): speed_multiplier=1.0,
    capacity_multiplier=1.0, is_closed=False.

    TODO (for later): state reversal (v2 scope — floods are persistent in v1).
    """

    speed_multiplier: float = 1.0
    capacity_multiplier: float = 1.0
    is_closed: bool = False


class NetworkState:
    """Mutable runtime state of the road network under flood conditions.

    The router calls get_edge_state() to incorporate flood impacts into
    edge cost calculations (pull pattern — no push notification, no
    NetworkX graph mutation).

    TODO (for later): reversal events, per-tick state snapshots (v2 scope).
    """

    def __init__(self) -> None:
        self._edge_states: dict[int, EdgeState] = {}

    def apply_event(self, event: FloodEvent) -> None:
        """Apply a flood event to the named edge's state.

        Flood events are PERSISTENT in v1: once applied at tick T, the edge
        remains in the degraded/closed state for the rest of the simulation.
        Multiple events on the same edge overwrite the previous state.

        Factor semantics:
        - CLOSED: sets is_closed=True (factor is ignored)
        - SPEED_REDUCTION: sets speed_multiplier=event.factor
        - CAPACITY_REDUCTION: sets capacity_multiplier=event.factor
        """
        state = self._edge_states.setdefault(event.edge_id, EdgeState())
        if event.impact == ImpactType.CLOSED:
            state.is_closed = True
        elif event.impact == ImpactType.SPEED_REDUCTION:
            state.speed_multiplier = event.factor
        elif event.impact == ImpactType.CAPACITY_REDUCTION:
            state.capacity_multiplier = event.factor

    def get_edge_state(self, edge_id: int) -> EdgeState:
        """Return current state for edge_id.

        Returns a baseline EdgeState() with all defaults if no flood event
        has ever fired on this edge (avoids KeyError for callers).
        """
        return self._edge_states.get(edge_id, EdgeState())
