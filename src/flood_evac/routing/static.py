"""
The Static Router

Contributor: Michael - local-knowledge routing, imperfect information,
information lag, and known-subgraph fallback behavior.

This router calculates a path once when the agent departs and never looks back.
It uses NetworkX's multi-source Dijkstra starting backwards from all exit nodes 
simultaneously, which makes finding the nearest exit extremely fast

It also supports `information_access`. If an agent has limited information, 
it might try to route through an edge that is actually flooded and closed
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import networkx as nx

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


# writer: Omar
def _make_degraded_cost_fn(
    network_state: "NetworkState",
    information_access: float,
    rng: random.Random,
    reversed_graph: bool = False,
    agent: "Agent | None" = None,
):
    """
    Build a custom routing cost function that simulates imperfect information

    If an agent doesn't have a radio or internet (information_access < 1.0), they 
    might not know a road is flooded. This function randomly hides closures from 
    them based on their access level, leading them to make bad routing choices

    Args:
        network_state: The live network state with the current speeds and capacities
        information_access: From 0.0 (knows nothing) to 1.0 (omniscient)
        rng: The seeded random generator so the agent makes consistent mistakes
        reversed_graph: Since Dijkstra runs backwards from exits, the graph is 
            reversed. We need to flip (u, v) back to (v, u) to check edge states
    """
    # Information lag (audit 3.2): a lagged agent reads a stale network snapshot
    # so it routes on old closure/queue info. lag 0 == live state.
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
            ff_time = attrs.get("ff_time_sec", math.inf)
            # When using a reversed graph, edges (u,v) in reversed correspond to
            # original (v,u), so look up state with swapped node order.
            state_key = (v, u, key) if reversed_graph else (u, v, key)
            state = states.get(state_key)
            if state is None or state.speed_multiplier == 0.0:
                # Agent sees closure with probability = information_access
                if rng.random() < information_access:
                    edge_cost = math.inf  # sees the closure, avoids edge
                else:
                    edge_cost = ff_time  # blind to closure, treats as open
            else:
                edge_cost = ff_time / state.speed_multiplier
            best = min(best, edge_cost)
        return best

    return cost_fn


class StaticRouter:
    """
    The "set it and forget it" routing strategy. Finds a route once and never changes it

    Under the hood, we flip the graph backwards and run Dijkstra from all the 
    exit nodes simultaneously to efficiently find the shortest path to safety

    Args:
        reroute_interval: We don't actually use this here since we never reroute, 
                          but we keep it so the factory can treat all routers the same
    """

    # writer: Omar
    def __init__(self, reroute_interval: int = 10) -> None:
        # reroute_interval unused — StaticRouter never reroutes
        self._free_flow_cache_key: tuple[int, ...] | None = None
        self._free_flow_paths: dict[int, list[int]] | None = None

    @staticmethod
    def _is_free_flow(network_state: "NetworkState") -> bool:
        return all(
            state.speed_multiplier == 1.0 and state.capacity_multiplier == 1.0
            for state in network_state._states.values()
        )

    @staticmethod
    def _free_flow_cost_fn(u: int, v: int, parallel_edges: dict) -> float:
        return min(
            attrs.get("ff_time_sec", math.inf)
            for attrs in parallel_edges.values()
        )

    # writer: Omar
    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """
        Calculate the shortest path out of here

        Args:
            agent: The person we're trying to evacuate (we need their info access level)
            graph: The base road network
            network_state: The live traffic and flood status right now
            exit_node_ids: Where safety is

        Returns:
            A list of nodes to drive down: [current_node, ..., safe_exit]
            If there's no way out at all, we hand back [] and they get marked TRAPPED
        """
        if agent.current_node_id is None:
            return []

        # Agents with partial topological knowledge cannot use the shared
        # free-flow cache (paths differ per agent). Full-knowledge agents in
        # free flow still use the fast path.
        full_knowledge = getattr(agent, "local_knowledge", 1.0) >= 1.0

        if full_knowledge and self._is_free_flow(network_state):
            cache_key = tuple(sorted(exit_node_ids))
            if self._free_flow_cache_key != cache_key or self._free_flow_paths is None:
                reversed_graph = graph.reverse(copy=False)
                _, self._free_flow_paths = nx.multi_source_dijkstra(
                    reversed_graph,
                    sources=set(exit_node_ids),
                    weight=self._free_flow_cost_fn,
                )
                self._free_flow_cache_key = cache_key

            reversed_path = self._free_flow_paths.get(agent.current_node_id)
            if reversed_path is None:
                return []
            return list(reversed(reversed_path))

        # First try the agent's known subgraph. Legacy/default behavior falls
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
        cost_fn = _make_degraded_cost_fn(
            network_state,
            agent.information_access,
            rng,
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
        #The Static Router never triggers rerouting, so this always returns False
        return False
