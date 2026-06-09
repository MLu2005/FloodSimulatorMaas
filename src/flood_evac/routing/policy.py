"""
The Routing Policy Protocol

Contributor: Michael - routing policy interface used by the local-knowledge,
information-aware, adaptive, and congestion-aware routing implementations.

This lays out the exact interface that every routing strategy needs to implement
We're using `typing.Protocol` here, so as long as a router class has these methods, 
it works—no strict base class inheritance is needed
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

import networkx as nx

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


class RoutingPolicy(Protocol):
    """
    The blueprint for all our routing strategies

    If you're building a new router, you just need to implement `compute_route()` 
    and `should_reroute()`
    
    Keep in mind: The engine applying the routes handles the `rerouting_willingness` 
    check, so the router itself doesn't need to worry about the agent's willingness to listen
    """

    # writer: Omar
    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """
        Calculate the best path from where the agent currently is, all the way to an exit

        Returns:
            A list of node IDs forming a path (from current_node_id to the exit)
            If no escape route is possible, this should return an empty list `[]`
        """
        ...

    # writer: Omar
    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """
        Check if we should bother finding a new route for this agent right now
        Note: returning True just means the environment changed enough to warrant 
        rerouting. The engine will still decide if the agent complies
        """
        ...
