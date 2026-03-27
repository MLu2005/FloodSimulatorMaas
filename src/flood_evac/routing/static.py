"""
StaticRouter: computes route once at departure, never reroutes.

Uses nx.multi_source_dijkstra_path on the original (frozen) graph for efficient
multi-exit nearest-path computation. Supports information_access degradation:
agents with partial information treat some closed edges as open.
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import networkx as nx

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


def _make_degraded_cost_fn(
    network_state: "NetworkState",
    information_access: float,
    rng: random.Random,
    reversed_graph: bool = False,
):
    """Return cost function that degrades agent's awareness of closed edges.

    Agents with information_access < 1.0 treat closed edges (speed_multiplier=0.0)
    as open with probability (1 - information_access). This produces suboptimal
    routes for agents with limited information.

    Args:
        network_state: Current network state with per-edge speed/capacity multipliers.
        information_access: Fraction of disruptions agent can observe [0.0, 1.0].
        rng: Seeded random.Random for reproducibility (seed = agent.agent_id).
        reversed_graph: If True, swap (u, v) -> (v, u) for state lookup since the
            graph has been reversed but _states still uses original (u, v, key) keys.
    """
    states = network_state._states

    def cost_fn(u: int, v: int, parallel_edges: dict) -> float:
        best = math.inf
        for key, attrs in parallel_edges.items():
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
    """Routing strategy that computes a route once and never reroutes.

    Uses multi-source Dijkstra to efficiently find the path to the nearest
    exit regardless of how many exits exist.

    Args:
        reroute_interval: Unused. Present for interface symmetry.
    """

    def __init__(self, reroute_interval: int = 10) -> None:
        # reroute_interval unused — StaticRouter never reroutes
        pass

    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """Compute shortest path from agent.current_node_id to nearest exit.

        Args:
            agent: Agent needing a route (uses agent_id and information_access).
            graph: Frozen MultiDiGraph of the road network.
            network_state: Current per-edge runtime state.
            exit_node_ids: All valid evacuation exit nodes.

        Returns:
            Ordered list [current_node_id, ..., exit_node_id].
            Returns [] if no path exists (caller marks agent TRAPPED).
        """
        if agent.current_node_id is None:
            return []

        rng = random.Random(agent.agent_id)
        cost_fn = _make_degraded_cost_fn(network_state, agent.information_access, rng, reversed_graph=True)

        try:
            # Reverse graph so Dijkstra traverses edges backwards from exits.
            # multi_source_dijkstra on reversed graph: sources=exits,
            # returns distances and paths keyed by node.
            reversed_graph = graph.reverse(copy=False)
            distances, paths = nx.multi_source_dijkstra(
                reversed_graph, sources=set(exit_node_ids), weight=cost_fn
            )
            dist = distances.get(agent.current_node_id)
            if dist is None or dist == math.inf:
                # Node unreachable or only reachable via infinite-cost (blocked) edges
                return []
            reversed_path = paths.get(agent.current_node_id)
            if reversed_path is None:
                return []
            # path is from exit → current_node; reverse for agent's travel direction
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
        """StaticRouter never triggers rerouting."""
        return False
