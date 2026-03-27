"""
CongestionAwareRouter: routing with dynamic queue-delay cost.

Cost formula per edge:
    cost = ff_time_sec / speed_multiplier  +  congestion_weight * (queue_count / effective_capacity)
    effective_capacity = capacity_veh_per_hour * capacity_multiplier * (tick_duration_sec / 3600)

Guards:
    speed_multiplier == 0.0 → cost = math.inf (edge blocked)
    effective_capacity == 0  → congestion term = math.inf

should_reroute: delegates to AdaptiveRouter logic (blockage + interval).
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import networkx as nx

from flood_evac.routing.adaptive import AdaptiveRouter

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


def _make_congestion_cost_fn(
    network_state: "NetworkState",
    information_access: float,
    rng: random.Random,
    congestion_weight: float,
    tick_duration_sec: float = 5.0,
    reversed_graph: bool = False,
):
    """Return a cost function combining free-flow time and queue delay.

    Args:
        network_state: Current per-edge state (speed, capacity, queue).
        information_access: Agent's fraction of network disruption visible.
        rng: Seeded Random for information_access degradation.
        congestion_weight: Weight for congestion term [0.0, 1.0].
        tick_duration_sec: Seconds per tick for capacity unit conversion.
        reversed_graph: If True, swap (u, v) -> (v, u) for state lookup since the
            graph has been reversed but _states still uses original (u, v, key) keys.
    """
    states = network_state._states

    def cost_fn(u: int, v: int, parallel_edges: dict) -> float:
        best = math.inf
        for key, attrs in parallel_edges.items():
            # When using a reversed graph, swap node order for state lookup
            state_key = (v, u, key) if reversed_graph else (u, v, key)
            state = states.get(state_key)
            ff_time = attrs.get("ff_time_sec", math.inf)
            cap_veh_hr = attrs.get("capacity_veh_per_hour", 0.0)

            if state is None:
                best = min(best, math.inf)
                continue

            # Blocked edge
            if state.speed_multiplier == 0.0:
                if rng.random() < information_access:
                    best = min(best, math.inf)  # sees closure
                else:
                    best = min(best, ff_time)   # blind to closure
                continue

            # Free-flow component
            ff_cost = ff_time / state.speed_multiplier

            # Congestion component
            effective_capacity = cap_veh_hr * state.capacity_multiplier * (tick_duration_sec / 3600.0)
            if effective_capacity <= 0:
                congestion_term = math.inf
            else:
                congestion_term = state.queue_count / effective_capacity

            edge_cost = ff_cost + congestion_weight * congestion_term
            best = min(best, edge_cost)
        return best

    return cost_fn


class CongestionAwareRouter:
    """Routing strategy that incorporates live queue counts into edge costs.

    Args:
        reroute_interval: Ticks between forced recomputation (from RoutingConfig).
        congestion_weight: Weight for queue-delay term (from RoutingConfig).
        tick_duration_sec: Seconds per tick for capacity conversion (from SimulationConfig).
    """

    def __init__(
        self,
        reroute_interval: int = 10,
        congestion_weight: float = 0.5,
        tick_duration_sec: float = 5.0,
    ) -> None:
        self._adaptive = AdaptiveRouter(reroute_interval=reroute_interval)
        self._congestion_weight = congestion_weight
        self._tick_duration_sec = tick_duration_sec

    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """Compute route using congestion-weighted edge costs."""
        if agent.current_node_id is None:
            return []

        rng = random.Random(agent.agent_id)
        cost_fn = _make_congestion_cost_fn(
            network_state,
            agent.information_access,
            rng,
            self._congestion_weight,
            self._tick_duration_sec,
            reversed_graph=True,
        )

        try:
            reversed_graph = graph.reverse(copy=False)
            distances, paths = nx.multi_source_dijkstra(
                reversed_graph, sources=set(exit_node_ids), weight=cost_fn
            )
            dist = distances.get(agent.current_node_id)
            if dist is None or dist == math.inf:
                return []
            reversed_path = paths.get(agent.current_node_id)
            if reversed_path is None:
                return []
            return list(reversed(reversed_path))
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """Delegate to AdaptiveRouter.should_reroute (blockage + interval + compliance)."""
        return self._adaptive.should_reroute(agent, graph, network_state, current_tick)
