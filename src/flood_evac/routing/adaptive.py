"""
AdaptiveRouter: reroutes when edges are blocked or interval elapsed.

Extends StaticRouter compute_route logic. should_reroute() triggers when:
1. Any edge on the agent's remaining route is blocked (speed_multiplier == 0.0)
2. current_tick % reroute_interval == 0 (periodic refresh)

Compliance gate: if random() > compliance_rate, should_reroute returns False
even when a reroute is warranted. This simulates non-compliant agents who
ignore official rerouting instructions.

Seeding: random.Random(agent.agent_id) for deterministic compliance sampling.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING

import networkx as nx

from flood_evac.routing.static import StaticRouter, _make_degraded_cost_fn

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


class AdaptiveRouter:
    """Routing strategy that recomputes routes on blockage or at intervals.

    Args:
        reroute_interval: Number of ticks between forced route recomputation.
                          Must be > 0. Sourced from RoutingConfig.reroute_interval.
    """

    def __init__(self, reroute_interval: int = 10) -> None:
        if reroute_interval <= 0:
            raise ValueError(f"reroute_interval must be > 0, got {reroute_interval}")
        self._reroute_interval = reroute_interval
        self._static = StaticRouter()

    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """Delegate to StaticRouter.compute_route (information_access applies)."""
        return self._static.compute_route(agent, graph, network_state, exit_node_ids)

    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """Return True if agent should recompute their route.

        Triggers:
        - Any edge on the remaining route has speed_multiplier == 0.0, OR
        - current_tick % reroute_interval == 0

        Compliance gate: sample random() with seed=agent.agent_id. If the
        sampled value > compliance_rate, agent ignores reroute even if triggered.

        Args:
            agent: Agent whose route and compliance_rate are checked.
            graph: Road network graph (used to check edge existence for blockage).
            network_state: Used to check per-edge speed_multiplier.
            current_tick: Current simulation tick.

        Returns:
            True if the route should be recomputed AND agent complies.
        """
        # Determine if reroute is warranted
        reroute_warranted = False

        # Check 1: interval trigger
        if current_tick % self._reroute_interval == 0:
            reroute_warranted = True

        # Check 2: blockage on remaining route
        if not reroute_warranted and agent.route and agent.current_node_id is not None:
            try:
                current_idx = agent.route.index(agent.current_node_id)
                remaining = agent.route[current_idx:]
            except ValueError:
                remaining = agent.route

            for i in range(len(remaining) - 1):
                u, v = remaining[i], remaining[i + 1]
                # Check all parallel edges between u and v
                if graph.has_edge(u, v):
                    for key in graph[u][v]:
                        state = network_state._states.get((u, v, key))
                        if state is not None and state.speed_multiplier == 0.0:
                            reroute_warranted = True
                            break
                if reroute_warranted:
                    break

        if not reroute_warranted:
            return False

        # Compliance gate: non-compliant agents ignore reroute
        rng = random.Random(agent.agent_id + current_tick)  # tick-varied seed
        return rng.random() < agent.compliance_rate
