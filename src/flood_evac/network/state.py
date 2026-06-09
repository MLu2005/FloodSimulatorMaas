# Co-authored-by: lars <lars.van.dijnen@gmail.com>
"""
Runtime mutable state overlay for the road network

Contains two public classes:

* EdgeState, a lightweight dataclass holding mutable fields per edge:
  speed_multiplier, capacity_multiplier, storage_multiplier, occupancy, queue_count

* NetworkState a container that initialises one EdgeState per edge from a
  CanonicalNetwork (or any duck-typed object with a .graph MultiDiGraph) and
  exposes per-edge get/set accessors. Supports municipal intervention methods:
  apply_intervention(), apply_capacity_addition(), apply_intervention_closure()

Design notes:
- NetworkState accepts any object with a .graph attribute (duck-typed) so it
  can be unit-tested with a SimpleNamespace stub without importing CanonicalNetwork
- _edge_id_to_key maps int(edge_id) -> (u, v, key) for every edge that
  carries an edge_id attribute; float edge_ids (e.g. 100.0) are cast to int
  during init
- Not thread-safe
- _intervention_closures tracks edges closed by municipal intervention (distinct
  from flood closures)
- _contraflow_edges tracks edge IDs marked for contraflow direction reversal

TODO (for later):
- Per-edge historical state logging for bottleneck analysis
- Thread-safe variant (not needed for v1 single-threaded engine)
- Full bidirectional contraflow (adding reverse edges to the graph)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flood_evac.config.models import InterventionConfig


# Flood depth (m) at or above which an edge is closed for all traffic.
FLOOD_DEEP_THRESHOLD_M = 0.3


# writer: Omar
def speed_multiplier_from_depth(depth_m: float) -> float:
    """Map flood depth in meters to a speed multiplier

    depth <= 0      -> 1.0 (dry, full speed)
    0 < depth < 0.3 -> linear drop from 1.0 down to 0.1 (shallow, slowed)
    depth >= 0.3    -> 0.0 (deep, closed)

    Single source of truth so hazard wiring and tests agree.
    """
    if depth_m <= 0.0:
        return 1.0
    if depth_m >= FLOOD_DEEP_THRESHOLD_M:
        return 0.0
    # linear interpolate 1.0 -> 0.1 over (0, threshold)
    frac = depth_m / FLOOD_DEEP_THRESHOLD_M
    return 1.0 - 0.9 * frac


@dataclass
class EdgeState:
    """Runtime mutable state for a single road network edge

    All state is independent of the immutable CanonicalNetwork. Multipliers
    start at 1.0 (unaffected). Setting speed_multiplier to 0.0 marks the edge
    as closed, the routing graph will assign it infinite cost

    occupancy and queue_count are maintained by MovementEngine and
    are the single source of truth for edge load

    TODO (for later): per-edge historical state logging for bottleneck analysis.
    Not thread-safe (v1 is single-threaded)
    """
    speed_multiplier: float = 1.0
    capacity_multiplier: float = 1.0
    storage_multiplier: float = 1.0
    flood_depth_m: float = 0.0
    occupancy: int = 0
    queue_count: int = 0


class NetworkState:
    """Mutable runtime state overlay over a canonical road network

    Holds one EdgeState per edge in the source graph. All mutation of
    edge-level runtime state goes through this class; the underlying
    CanonicalNetwork graph remains frozen (immutable)

    Parameters
    
    canonical:
        Any object with a .graph attribute that is a NetworkX MultiDiGraph
        whose edges carry edge_id, ff_time_sec, and related attributes
        Duck-typed so unit tests can pass a SimpleNamespace stub

    Attributes
    
    _canonical:
        Reference to the canonical object passed at construction
    _states:
        dict mapping (u, v, key) -> EdgeState for every directed edge
    _edge_id_to_key:
        dict mapping int(edge_id) -> (u, v, key) for edges that carry an
        edge_id attribute. Float edge_ids are cast to int during init
    """

    # writer: Omar
    def __init__(self, canonical: Any) -> None:
        """Initialise one EdgeState per edge from canonical.graph

        Iterates canonical.graph.edges(keys=True, data=True) to build:
        - _states: one fresh EdgeState per (u, v, key)
        - _edge_id_to_key: reverse lookup from integer edge_id to (u, v, key)

        Parameters

        canonical:
            Object with a .graph attribute that is a NetworkX MultiDiGraph.
            Must expose edges via .edges(keys=True, data=True)
        """
        self._canonical = canonical
        self._states: dict[tuple[int, int, int], EdgeState] = {}
        self._edge_id_to_key: dict[int, tuple[int, int, int]] = {}
        self._intervention_closures: set[int] = set()
        # Set of edge_ids closed by municipal intervention (distinct from flood closures)
        self._contraflow_edges: set[int] = set()
        # Set of edge_ids marked for contraflow (direction reversal)
        self._contraflow_reversed: set[tuple[int, int, int]] = set()
        # Set of (u, v, key) of opposing edges closed by contraflow
        # Ring buffer of past _states snapshots for information-lag perception
        # (audit 3.2). None until configure_history() enables it.
        self._history: Any = None

        for u, v, key, data in canonical.graph.edges(keys=True, data=True):
            edge_key = (u, v, key)
            self._states[edge_key] = EdgeState()
            edge_id = data.get("edge_id")
            if edge_id is not None:
                self._edge_id_to_key[int(edge_id)] = edge_key

    # writer: Omar
    def configure_history(self, max_lag: int) -> None:
        """Enable per-tick state history for information-lag perception.

        max_lag = largest agent information_lag_ticks. 0 disables history (no
        snapshot copying overhead when no agent uses lag).
        """
        from collections import deque
        if max_lag and max_lag > 0:
            self._history = deque(maxlen=max_lag + 1)
        else:
            self._history = None

    # writer: Omar
    def push_history(self) -> None:
        """Snapshot the current per-edge state for later lagged reads.

        Called once per tick by the engine. No-op when history is disabled.
        """
        if self._history is None:
            return
        import dataclasses
        snap = {k: dataclasses.replace(s) for k, s in self._states.items()}
        self._history.appendleft(snap)

    # writer: Omar
    def lagged_states(self, lag: int) -> dict:
        """Return the per-edge state dict an agent perceives given its info lag.

        lag <= 0 (or history disabled) returns the live `_states`. Otherwise
        returns the snapshot from `lag` ticks ago, or the oldest available if
        history is not yet that deep. Routers read closures/queues from this so
        a lagged agent acts on stale road information (audit 3.2).
        """
        if not lag or lag <= 0 or self._history is None:
            return self._states
        if lag < len(self._history):
            return self._history[lag]
        if self._history:
            return self._history[-1]
        return self._states

    # writer: Omar
    def get_edge_state(self, u: int, v: int, key: int) -> EdgeState:
        """Return the EdgeState for the directed edge (u, v, key)

        Parameters
        u:
            Source node ID
        v:
            Target node ID
        key:
            MultiDiGraph edge key (0 for most edges; >0 for parallel edges)

        Returns
        EdgeState
            Mutable EdgeState object for the specified edge
        """
        return self._states[(u, v, key)]

    # writer: Omar
    def set_speed_multiplier(self, u: int, v: int, key: int, value: float) -> None:
        """Set the speed multiplier for edge (u, v, key)

        Parameters
        u, v, key:
            Edge identifier (source node, target node, MultiDiGraph key)
        value:
            New speed multiplier. 1.0 = unaffected; 0.0 = edge closed
        """
        self._states[(u, v, key)].speed_multiplier = value

    # writer: Omar
    def set_capacity_multiplier(self, u: int, v: int, key: int, value: float) -> None:
        """Set the capacity multiplier for edge (u, v, key)

        Parameters
        u, v, key:
            Edge identifier
        value:
            New capacity multiplier. 1.0 = full capacity; <1.0 = reduced
        """
        self._states[(u, v, key)].capacity_multiplier = value

    # writer: Omar
    def set_occupancy(self, u: int, v: int, key: int, count: int) -> None:
        """Set the current vehicle occupancy for edge (u, v, key)

        Parameters
        u, v, key:
            Edge identifier
        count:
            Number of vehicles currently occupying the edge
        """
        self._states[(u, v, key)].occupancy = count

    # writer: Omar
    def set_queue_count(self, u: int, v: int, key: int, count: int) -> None:
        """Set the queue count for edge (u, v, key)

        Parameters
        ----------
        u, v, key:
            Edge identifie
        count:
            Number of vehicles queued at the downstream end of the edge.
        """
        self._states[(u, v, key)].queue_count = count

    # writer: Omar
    def apply_capacity_addition(self, edge_id: int, factor: float) -> None:
        """Multiply the capacity multiplier of edge_id by factor

        Used for structural interventions that boost road capacity (e.g. opening
        a contraflow lane, deploying traffic management). factor > 1.0 increases
        capacity beyond baseline. Requires edge_id to exist in _edge_id_to_key

        Parameters
        edge_id:
            Integer edge ID from the canonical network
        factor:
            Multiplicative factor applied to current capacity_multiplier. Must be > 0

        Raises
        KeyError
            If edge_id is not found in _edge_id_to_key
        """
        edge_key = self._edge_id_to_key[edge_id]
        self._states[edge_key].capacity_multiplier *= factor

    # writer: Omar
    def apply_flood_depth(self, edge_id: int, depth_m: float) -> None:
        """Set flood depth on an edge and derive its road-impairment state

        Stores depth_m on the EdgeState (graph stays immutable) and sets
        speed_multiplier via speed_multiplier_from_depth. Deep water closes
        the edge by setting both speed and capacity to 0; shallow water slows
        it while keeping capacity unchanged.

        Parameters
        edge_id:
            Integer edge ID from the canonical network
        depth_m:
            Flood depth in meters (>= 0)

        Raises
        KeyError
            If edge_id is not found in _edge_id_to_key
        """
        edge_key = self._edge_id_to_key[edge_id]
        state = self._states[edge_key]
        state.flood_depth_m = depth_m
        state.speed_multiplier = speed_multiplier_from_depth(depth_m)
        state.capacity_multiplier = 0.0 if depth_m >= FLOOD_DEEP_THRESHOLD_M else 1.0

    # writer: Omar
    def recover_edge(self, edge_id: int) -> None:
        """Reopen an edge after the water recedes (flood recession).

        Resets speed and capacity multipliers to 1.0 and clears flood depth, so
        a closure is no longer permanent. Used by RECOVERY hazard events.

        Raises
        KeyError
            If edge_id is not found in _edge_id_to_key
        """
        edge_key = self._edge_id_to_key[edge_id]
        state = self._states[edge_key]
        state.flood_depth_m = 0.0
        state.speed_multiplier = 1.0
        state.capacity_multiplier = 1.0

    # writer: Omar
    def apply_contraflow(self, edge_id: int, factor: float) -> None:
        """Apply contraflow on edge_id by reversing the opposing carriageway

        Contraflow on directed edge (u, v) repurposes the opposing lanes:
        - boost the outbound edge (u, v) capacity and storage by factor
          (factor = 2.0 means the opposing carriageway is added)
        - keep (u, v) open
        - close all opposing edges (v, u, *) since their lanes are reused, so
          no opposing traffic. Record them in _contraflow_reversed for audit

        The canonical graph is not modified; only EdgeState is mutated

        Parameters
        edge_id:
            Integer edge ID of the outbound edge to gain lanes
        factor:
            Multiplicative factor for capacity_multiplier and storage_multiplier.
            Must be > 1.0

        Raises
        KeyError
            If edge_id is not found in _edge_id_to_key
        """
        u, v, key = self._edge_id_to_key[edge_id]
        fwd = self._states[(u, v, key)]
        fwd.capacity_multiplier *= factor
        fwd.storage_multiplier *= factor

        # Close opposing carriageway (v, u, *) if present
        for (su, sv, sk) in self._states:
            if su == v and sv == u:
                self._states[(su, sv, sk)].speed_multiplier = 0.0
                self._contraflow_reversed.add((su, sv, sk))

    # writer: Omar
    def apply_intervention_closure(self, edge_id: int) -> None:
        """Close an edge as a municipal intervention (selective closure)

        Sets speed_multiplier to 0.0 making the edge impassable for routing
        Records the closure in _intervention_closures for audit purposes
        Persistent for remainder of simulation (no automatic reversal)

        Parameters
        edge_id:
            Integer edge ID from the canonical network

        Raises
        ------
        KeyError
            If edge_id is not found in _edge_id_to_key
        """
        edge_key = self._edge_id_to_key[edge_id]
        self._states[edge_key].speed_multiplier = 0.0
        self._intervention_closures.add(edge_id)

    # writer: Omar
    def apply_intervention(self, config: "InterventionConfig") -> None:
        """Apply all intervention specifications from an InterventionConfig

        Processes all four intervention types in order:
        1. capacity_additions: boosts edge capacity by a factor
        2. closures: closes edges as selective municipal closures
        3. contraflow_edges: boosts outbound edge and closes the opposing one
        4. emergency_links: adds new temporary edges to the graph

        The contraflow_edges list boosts the outbound edge capacity and storage
        and closes the opposing carriageway (its lanes are reused). The canonical
        graph stays immutable; only EdgeState is changed

        Parameters
        config:
            InterventionConfig from scenario YAML. All lists may be empty
        """
        for link in getattr(config, "emergency_links", []):
            # Real length/lanes from config, not a 1 m teleport edge. ff_time
            # is the real drive time at the link's free-flow speed.
            speed_mps = link.speed_kph * 1000 / 3600
            self._canonical.graph.add_edge(
                link.from_node,
                link.to_node,
                key=0,
                length_m=link.length_m,
                ff_time_sec=link.length_m / speed_mps,
                speed_kph=link.speed_kph,
                highway="emergency",
                lanes_est=link.lanes_est,
                capacity_veh_per_hour=link.capacity_veh_per_hour
            )
            self._states[(link.from_node, link.to_node, 0)] = EdgeState()

        for addition in config.capacity_additions:
            self.apply_capacity_addition(addition.edge_id, addition.capacity_factor)
        for edge_id in config.closures:
            self.apply_intervention_closure(edge_id)
        for edge_id in config.contraflow_edges:
            self.apply_contraflow(edge_id, config.contraflow_capacity_factor)
            self._contraflow_edges.add(edge_id)

    # writer: Omar
    def get_routing_cost_fn(self):
        """Return a weight callable for use with nx.dijkstra_path(weight=fn)

        The returned function reads current EdgeState at call time, so routing
        always reflects the latest flood/intervention modifications

        For MultiDiGraph: callable receives (u, v, {key: attr_dict, ...})
        Returns the minimum cost across all parallel edges between u and v
        A closed edge (speed_multiplier == 0.0) contributes math.inf

        Cost formula: ff_time_sec / speed_multiplier
        Guard: speed_multiplier == 0.0 -> math.inf

        The closure captures self._states by reference (not a copy), so the cost
        function always reflects the latest state without requiring re-creation

        Return
        callable
            Function with signature (u: int, v: int, parallel_edges: dict) -> float
            suitable for passing as the ``weight`` parameter to nx.dijkstra_path
        """
        states = self._states

        # writer: Omar
        def cost_fn(u: int, v: int, parallel_edges: dict) -> float:
            best = math.inf
            for key, attrs in parallel_edges.items():
                ff_time = attrs.get("ff_time_sec", math.inf)
                state = states.get((u, v, key))
                if state is None or state.speed_multiplier == 0.0:
                    edge_cost = math.inf
                else:
                    edge_cost = ff_time / state.speed_multiplier
                best = min(best, edge_cost)
            return best

        return cost_fn
