"""
The Adaptive Router

Contributor: Michael - compliance-gated rerouting, lookahead-limited blockage
checks, and reroute reason tracking.

This strategy acts just like the Static Router when finding a path, but it 
actively monitors the network and recalculates when things go wrong

It triggers a reroute if:
1) A flood suddenly blocks a road the agent was planning to take (speed drops to 0)
2) A certain amount of time has passed (`reroute_interval`), acting as a periodic GPS refresh

It also introduces the concept of compliance. Even if a reroute is desperately 
needed, we do a dice roll against the agent's `compliance_rate`. If they are 
stubborn (non-compliant), they'll completely ignore the reroute instructions and 
stick to their original, possibly doomed, path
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
    """
    A smart router that adapts to changing road conditions

    Args:
        reroute_interval: How many ticks to wait before forcing a route refresh 
                          (like a GPS recalculating periodically). Must be > 0
    """

    # writer: Omar
    def __init__(self, reroute_interval: int = 10) -> None:
        if reroute_interval <= 0:
            raise ValueError(f"reroute_interval must be > 0, got {reroute_interval}")
        self._reroute_interval = reroute_interval
        self._static = StaticRouter()

    # writer: Omar
    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        #Just use the static router's Dijkstra math to find the actual path
        return self._static.compute_route(agent, graph, network_state, exit_node_ids)

    # writer: Omar
    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """
        Decide if it's time for this agent to find a new path

        We trigger a reroute if the interval timer pops, or if we look ahead on 
        the agent's planned route and see that a road has been washed out (speed == 0)

        If a reroute is needed, we do a final check against the agent's `compliance_rate`
        If they fail the roll, they ignore the advice and we return False anyway

        Args:
            agent: The driver we're evaluating
            graph: The base road network
            network_state: The live traffic/flood state
            current_tick: The clock, used for interval checks

        Returns:
            True if we should reroute AND the agent agrees to reroute
        """
        # Determine if reroute is warranted. lookahead_edges=0 preserves the
        # older full-route blockage check; positive values bound perception to
        # the next N edges on the planned route.
        reroute_warranted = False
        reroute_reason: str | None = None

        # Check 1) interval trigger
        if current_tick % self._reroute_interval == 0:
            reroute_warranted = True
            reroute_reason = "interval"

        # Check 2) blockage on visible remaining route
        if not reroute_warranted and agent.route and agent.current_node_id is not None:
            try:
                current_idx = agent.route.index(agent.current_node_id)
            except ValueError:
                current_idx = 0

            end_idx = len(agent.route) - 1
            lookahead = int(getattr(agent, "lookahead_edges", 0) or 0)
            if lookahead > 0:
                end_idx = min(current_idx + lookahead, end_idx)

            for i in range(current_idx, end_idx):
                u, v = agent.route[i], agent.route[i + 1]
                # Check all parallel edges between u and v
                if graph.has_edge(u, v):
                    for key in graph[u][v]:
                        state = network_state._states.get((u, v, key))
                        if state is not None and state.speed_multiplier == 0.0:
                            reroute_warranted = True
                            reroute_reason = "visible_blockage"
                            break
                if reroute_warranted:
                    break

        if not reroute_warranted:
            return False

        # Compliance gate) non-compliant agents ignore reroute
        rng = random.Random(agent.agent_id + current_tick)  # tick-varied seed
        if rng.random() < agent.compliance_rate:
            agent.last_reroute_reason = reroute_reason or "reroute"
            return True
        agent.last_reroute_reason = "reroute_rejected_compliance"
        return False
