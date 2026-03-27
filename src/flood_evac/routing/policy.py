"""
RoutingPolicy Protocol for the flood evacuation routing layer.

Defines the structural interface all router implementations must satisfy.
Uses typing.Protocol (structural subtyping) — no base class inheritance required.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import networkx as nx

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


class RoutingPolicy(Protocol):
    """Structural interface for all routing strategies.

    Implementations must provide compute_route() and should_reroute().
    The caller (MovementEngine) is responsible for applying
    agent.rerouting_willingness gate before accepting a should_reroute() result.
    """

    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """Compute a route from agent.current_node_id to the nearest exit.

        Returns:
            Ordered list of node IDs from current_node_id to exit (inclusive).
            Returns [] if no path exists (agent will be marked TRAPPED).
        """
        ...

    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """Return True if the agent's current route should be recomputed.

        Note: caller must apply agent.compliance_rate gate before rerouting.
        """
        ...
