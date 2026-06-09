"""
The Congestion-Aware Router, it actively watches the queue buildups at intersections

Contributor: Michael - congestion-aware route costs integrated with local
knowledge, information access, information lag, and adaptive rerouting.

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


# writer: Omar
def _make_congestion_cost_fn(
    network_state: "NetworkState",
    information_access: float,
    rng: random.Random,
    congestion_weight: float,
    tick_duration_sec: float = 5.0,
    reversed_graph: bool = False,
    agent: "Agent | None" = None,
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
    # Information lag (audit 3.2): lagged agents read a stale snapshot, so both
    # closures and live queue counts they route on are old. lag 0 == live.
    lag = getattr(agent, "information_lag_ticks", 0) if agent is not None else 0
    states = network_state.lagged_states(lag)

    from flood_evac.routing.knowledge import agent_knows_edge

    # writer: Omar
    def cost_fn(u: int, v: int, parallel_edges: dict) -> float:
        best = math.inf
        for key, attrs in parallel_edges.items():
            # Topological knowledge: skip edges the agent does not know
            if agent is not None and not agent_knows_edge(agent, attrs):
                continue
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

            # Congestion component, gated by information_access. Drivers do not
            # see queues on every road in the city — only roads they have info
            # about (ahead of them, via radio). With prob information_access the
            # agent perceives this edge's queue, otherwise it is blind to it and
            # treats the road as uncongested. Same perception model as closures
            # above, so information_access drives both. At 1.0 the agent sees all
            # queues (back-compat).
            if rng.random() < information_access:
                effective_capacity = cap_veh_hr * state.capacity_multiplier * (tick_duration_sec / 3600.0)
                if effective_capacity <= 0:
                    congestion_term = math.inf
                else:
                    congestion_term = state.queue_count / effective_capacity
            else:
                congestion_term = 0.0  # blind to this queue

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

    # writer: Omar
    def __init__(
        self,
        reroute_interval: int = 10,
        congestion_weight: float = 0.5,
        tick_duration_sec: float = 5.0,
    ) -> None:
        self._adaptive = AdaptiveRouter(reroute_interval=reroute_interval)
        self._congestion_weight = congestion_weight
        self._tick_duration_sec = tick_duration_sec

    # writer: Omar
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

        # Try the agent's known subgraph first. Legacy/default behavior falls
        # back to the full graph; strict local modes return [] so the engine can
        # model searching without confusing "no known route" with physical trap.
        route = self._dijkstra(agent, graph, network_state, exit_node_ids, use_knowledge=True)
        if route:
            return route
        if getattr(agent, "route_discovery_mode", "fallback_full_graph") != "fallback_full_graph":
            return []
        return self._dijkstra(agent, graph, network_state, exit_node_ids, use_knowledge=False)

    # writer: Omar
    def _dijkstra(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
        use_knowledge: bool,
    ) -> list[int]:
        rng = random.Random(agent.agent_id)
        cost_fn = _make_congestion_cost_fn(
            network_state,
            agent.information_access,
            rng,
            self._congestion_weight,
            self._tick_duration_sec,
            reversed_graph=True,
            agent=agent if use_knowledge else None,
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

    # writer: Omar
    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        #Just use the Adaptive Router's logic to figure out if we need a recalculation
        return self._adaptive.should_reroute(agent, graph, network_state, current_tick)
