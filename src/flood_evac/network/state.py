"""
Runtime mutable state overlay for the road network.

Provides two public classes:

* EdgeState -- a lightweight dataclass holding four mutable fields per edge:
  speed_multiplier, capacity_multiplier, occupancy, queue_count.

* NetworkState -- a container that initialises one EdgeState per edge from a
  CanonicalNetwork (or any duck-typed object with a .graph MultiDiGraph) and
  exposes per-edge get/set accessors. Supports municipal intervention methods:
  apply_intervention(), apply_capacity_addition(), apply_intervention_closure().

Design notes:
- NetworkState accepts any object with a .graph attribute (duck-typed) so it
  can be unit-tested with a SimpleNamespace stub without importing CanonicalNetwork.
- _edge_id_to_key maps int(edge_id) -> (u, v, key) for every edge that
  carries an edge_id attribute; float edge_ids (e.g. 100.0) are cast to int
  during init.
- Not thread-safe (v1 is single-threaded).
- _intervention_closures tracks edges closed by municipal intervention (distinct
  from flood closures).
- _contraflow_edges tracks edge IDs marked for contraflow direction reversal.

TODO (for later):
- Per-edge historical state logging for bottleneck analysis.
- Thread-safe variant (not needed for v1 single-threaded engine).
- Full bidirectional contraflow (adding reverse edges to the graph).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flood_evac.config.models import InterventionConfig


@dataclass
class EdgeState:
    """Runtime mutable state for a single road network edge.

    All state is independent of the immutable CanonicalNetwork. Multipliers
    start at 1.0 (unaffected). Setting speed_multiplier to 0.0 marks the edge
    as closed -- the routing graph will assign it infinite cost.

    occupancy and queue_count are maintained by MovementEngine and
    are the single source of truth for edge load.

    TODO (for later): per-edge historical state logging for bottleneck analysis.
    Not thread-safe (v1 is single-threaded).
    """
    speed_multiplier: float = 1.0
    capacity_multiplier: float = 1.0
    occupancy: int = 0
    queue_count: int = 0


class NetworkState:
    """Mutable runtime state overlay over a canonical road network.

    Holds one EdgeState per edge in the source graph. All mutation of
    edge-level runtime state goes through this class; the underlying
    CanonicalNetwork graph remains frozen (immutable).

    Parameters
    ----------
    canonical:
        Any object with a .graph attribute that is a NetworkX MultiDiGraph
        whose edges carry edge_id, ff_time_sec, and related attributes.
        Duck-typed so unit tests can pass a SimpleNamespace stub.

    Attributes
    ----------
    _canonical:
        Reference to the canonical object passed at construction.
    _states:
        dict mapping (u, v, key) -> EdgeState for every directed edge.
    _edge_id_to_key:
        dict mapping int(edge_id) -> (u, v, key) for edges that carry an
        edge_id attribute. Float edge_ids are cast to int during init.
    """

    def __init__(self, canonical: Any) -> None:
        """Initialise one EdgeState per edge from canonical.graph.

        Iterates canonical.graph.edges(keys=True, data=True) to build:
        - _states: one fresh EdgeState per (u, v, key)
        - _edge_id_to_key: reverse lookup from integer edge_id to (u, v, key)

        Parameters
        ----------
        canonical:
            Object with a .graph attribute that is a NetworkX MultiDiGraph.
            Must expose edges via .edges(keys=True, data=True).
        """
        self._canonical = canonical
        self._states: dict[tuple[int, int, int], EdgeState] = {}
        self._edge_id_to_key: dict[int, tuple[int, int, int]] = {}
        self._intervention_closures: set[int] = set()
        # Set of edge_ids closed by municipal intervention (distinct from flood closures)
        self._contraflow_edges: set[int] = set()
        # Set of edge_ids marked for contraflow (direction reversal)

        for u, v, key, data in canonical.graph.edges(keys=True, data=True):
            edge_key = (u, v, key)
            self._states[edge_key] = EdgeState()
            edge_id = data.get("edge_id")
            if edge_id is not None:
                self._edge_id_to_key[int(edge_id)] = edge_key

    def get_edge_state(self, u: int, v: int, key: int) -> EdgeState:
        """Return the EdgeState for the directed edge (u, v, key).

        Parameters
        ----------
        u:
            Source node ID.
        v:
            Target node ID.
        key:
            MultiDiGraph edge key (0 for most edges; >0 for parallel edges).

        Returns
        -------
        EdgeState
            Mutable EdgeState object for the specified edge.
        """
        return self._states[(u, v, key)]

    def set_speed_multiplier(self, u: int, v: int, key: int, value: float) -> None:
        """Set the speed multiplier for edge (u, v, key).

        Parameters
        ----------
        u, v, key:
            Edge identifier (source node, target node, MultiDiGraph key).
        value:
            New speed multiplier. 1.0 = unaffected; 0.0 = edge closed.
        """
        self._states[(u, v, key)].speed_multiplier = value

    def set_capacity_multiplier(self, u: int, v: int, key: int, value: float) -> None:
        """Set the capacity multiplier for edge (u, v, key).

        Parameters
        ----------
        u, v, key:
            Edge identifier.
        value:
            New capacity multiplier. 1.0 = full capacity; <1.0 = reduced.
        """
        self._states[(u, v, key)].capacity_multiplier = value

    def set_occupancy(self, u: int, v: int, key: int, count: int) -> None:
        """Set the current vehicle occupancy for edge (u, v, key).

        Parameters
        ----------
        u, v, key:
            Edge identifier.
        count:
            Number of vehicles currently occupying the edge.
        """
        self._states[(u, v, key)].occupancy = count

    def set_queue_count(self, u: int, v: int, key: int, count: int) -> None:
        """Set the queue count for edge (u, v, key).

        Parameters
        ----------
        u, v, key:
            Edge identifier.
        count:
            Number of vehicles queued at the downstream end of the edge.
        """
        self._states[(u, v, key)].queue_count = count

    def apply_capacity_addition(self, edge_id: int, factor: float) -> None:
        """Multiply the capacity multiplier of edge_id by factor.

        Used for structural interventions that boost road capacity (e.g. opening
        a contraflow lane, deploying traffic management). factor > 1.0 increases
        capacity beyond baseline. Requires edge_id to exist in _edge_id_to_key.

        Parameters
        ----------
        edge_id:
            Integer edge ID from the canonical network.
        factor:
            Multiplicative factor applied to current capacity_multiplier. Must be > 0.

        Raises
        ------
        KeyError
            If edge_id is not found in _edge_id_to_key.
        """
        edge_key = self._edge_id_to_key[edge_id]
        self._states[edge_key].capacity_multiplier *= factor

    def apply_intervention_closure(self, edge_id: int) -> None:
        """Close an edge as a municipal intervention (selective closure).

        Sets speed_multiplier to 0.0 making the edge impassable for routing.
        Records the closure in _intervention_closures for audit purposes.
        Persistent for remainder of simulation (no automatic reversal).

        Parameters
        ----------
        edge_id:
            Integer edge ID from the canonical network.

        Raises
        ------
        KeyError
            If edge_id is not found in _edge_id_to_key.
        """
        edge_key = self._edge_id_to_key[edge_id]
        self._states[edge_key].speed_multiplier = 0.0
        self._intervention_closures.add(edge_id)

    def apply_intervention(self, config: "InterventionConfig") -> None:
        """Apply all intervention specifications from an InterventionConfig.

        Processes all four intervention types in order:
        1. capacity_additions -- boosts edge capacity by a factor
        2. closures -- closes edges as selective municipal closures
        3. contraflow_edges -- records edges as reversed (closes original direction)
        4. emergency_links -- adds new temporary edges to the graph

        The contraflow_edges list marks edges as impassable in their original
        direction (simulating traffic reversal). Full bidirectional contraflow
        graph modification is something we can add later.

        Parameters
        ----------
        config:
            InterventionConfig from scenario YAML. All lists may be empty.
        """
        from flood_evac.config.models import InterventionConfig  # late import  # noqa: F401
        
        for link in getattr(config, "emergency_links", []):
            self._canonical.graph.add_edge(
                link.from_node, 
                link.to_node, 
                key=0,
                length_m=1.0,
                ff_time_sec=1.0 / (link.speed_kph * 1000 / 3600),
                speed_kph=link.speed_kph,
                highway="emergency",
                lanes_est=1.0,
                capacity_veh_per_hour=link.capacity_veh_per_hour
            )
            self._states[(link.from_node, link.to_node, 0)] = EdgeState()

        for addition in config.capacity_additions:
            self.apply_capacity_addition(addition.edge_id, addition.capacity_factor)
        for edge_id in config.closures:
            self.apply_intervention_closure(edge_id)
        for edge_id in config.contraflow_edges:
            self.apply_intervention_closure(edge_id)
            self._contraflow_edges.add(edge_id)

    def get_routing_cost_fn(self):
        """Return a weight callable for use with nx.dijkstra_path(weight=fn).

        The returned function reads current EdgeState at call time, so routing
        always reflects the latest flood/intervention modifications.

        For MultiDiGraph: callable receives (u, v, {key: attr_dict, ...}).
        Returns the minimum cost across all parallel edges between u and v.
        A closed edge (speed_multiplier == 0.0) contributes math.inf.

        Cost formula: ff_time_sec / speed_multiplier
        Guard: speed_multiplier == 0.0 -> math.inf (Python raises ZeroDivisionError
        on float / 0.0, so we must guard explicitly).

        The closure captures self._states by reference (not a copy), so the cost
        function always reflects the latest state without requiring re-creation.

        Returns
        -------
        callable
            Function with signature (u: int, v: int, parallel_edges: dict) -> float
            suitable for passing as the ``weight`` parameter to nx.dijkstra_path.
        """
        states = self._states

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
