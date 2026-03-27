"""
The Congestion-Aware Router, it actively watches the queue buildups at intersections

When calculating the cost of a road, it combines the free-flow driving time with 
a penalty for how backed up the queue is. The `congestion_weight` dictates how 
much agents hate sitting in traffic versus just taking a longer but clearer route

For rerouting logic, it acts exactly like the Adaptive Router (checks for blockages 
and reroutes periodically).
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
    """
    Build a custom routing cost function that heavily penalizes traffic jams

    This function adds a dynamic penalty based on how many cars are queued up 
    waiting to leave an edge. The smaller the edge's capacity, the worse a 
    queue of X cars is going to hurt

    Args:
        network_state: The live network state containing the queue_counts
        information_access: How well the agent knows about road closures (same as Static)
        rng: The seeded random generator
        congestion_weight: How much the agent hates traffic. 0.0 means they ignore queues, 
                           1.0 means they heavily penalize them
        tick_duration_sec: Used to convert hourly vehicle capacity into per-tick capacity
        reversed_graph: True if we're running Dijkstra backwards from the exits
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
    """
    A router that actively routes agents around traffic jams

    Args:
        reroute_interval: How often to refresh the route
        congestion_weight: The dial for how heavily we penalize queued-up roads
        tick_duration_sec: From the main simulation config, used for math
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
        #Find the fastest path out, heavily penalizing roads with long queues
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
        #Just use the Adaptive Router's logic to figure out if we need a recalculation
        return self._adaptive.should_reroute(agent, graph, network_state, current_tick)
