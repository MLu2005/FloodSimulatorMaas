"""
Ambulance Manager for the flood evacuation simulation engine

This module handles the deployment and movement of ambulances that
respond to trapped agents. Ambulances slowly evacuate trapped agents
with a small chance (0.15 by default) of the ambulance itself getting trapped.

Key features:
- Ambulances start at random or specified node IDs
- When a trapped agent is detected, nearest ambulance responds
- Ambulance moves to trapped agent, evacuates them over multiple ticks
- Low probability (0.15) of ambulance getting trapped during response

The AmbulanceManager is integrated into the SimulationEngine and
works alongside the DemandLayer to manage trapped agent evacuation.

#Written by Alexander
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import networkx as nx
from flood_evac.models.data import Ambulance, AmbulanceStatus 

if TYPE_CHECKING:
    from flood_evac.config.models import AmbulanceConfig
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.network.state import NetworkState


class AmbulanceManager:
    """Manages ambulance deployment and evacuation operations

    Parameters
    ----------
    config : AmbulanceConfig
        Configuration for ambulance deployment (count, initial positions,
        evacuation time, trap probability)
    network_state : NetworkState
        The mutable network state for routing and traversal
    movement_engine : MovementEngine
        Handles physical agent movement along edges
    exit_node_ids : list[int]
        Node IDs that count as evacuation exits
    seed : int
        Random seed for reproducibility

    Attributes
    ----------
    ambulances : list[Ambulance]
        List of all ambulance objects managed by this instance
    #Written by Alexander
    """

    def __init__(
        self,
        config: AmbulanceConfig,
        network_state: "NetworkState",
        movement_engine: "MovementEngine",
        exit_node_ids: list[int],
        seed: int = 42,
    ) -> None:
        self.config = config
        self.network_state = network_state
        self.movement_engine = movement_engine
        self.exit_node_ids = list(exit_node_ids)
        self.seed = seed
        self.rng = random.Random(seed)

        # Create ambulances with IDLE status at specified nodes
        self.ambulances: list[Ambulance] = []
        self._initialize_ambulances()

    def _initialize_ambulances(self) -> None:
        """Initialize ambulances at their starting positions"""
        graph = self.network_state._canonical.graph
        nodes = list(graph.nodes())

        if not nodes:
            return

        # Use configured initial positions if provided
        if self.config.initial_node_ids:
            start_nodes = self.config.initial_node_ids[: self.config.num_ambulances]
        else:
            # Randomly select nodes if none specified
            start_nodes = self.rng.sample(
                nodes, min(self.config.num_ambulances, len(nodes))
            )

        for i in range(len(start_nodes)):
            self.ambulances.append(
                Ambulance(
                    ambulance_id=i,
                    node_id=start_nodes[i],
                    status=AmbulanceStatus.IDLE,
                )
            )

    def get_nearest_idle_ambulance(
        self, trapped_agent_node_id: int
    ) -> Ambulance | None:
        """Find the nearest idle ambulance to a trapped agent

        Uses Dijkstra's shortest path with ambulance-specific routing cost function
        that accounts for:
        - +20% speed on normal roads (speed multiplier of 1.2)
        - 0.3x speed on flooded roads

        Parameters
        ----------
        trapped_agent_node_id : int
            Node ID where the trapped agent is located

        Returns
        -------
        Ambulance | None
            The nearest idle ambulance, or None if no ambulances available
        #Written by Alexander
        """
        graph = self.network_state._canonical.graph

        # Filter to only idle ambulances
        idle_ambulances = [
            a for a in self.ambulances if a.status == AmbulanceStatus.IDLE
        ]

        if not idle_ambulances:
            return None

        # Create ambulance-specific cost function for routing
        def ambulance_cost_fn(u: int, v: int, parallel_edges: dict) -> float:
            """Routing cost for ambulances with special speed rules."""
            best = math.inf
            for key, attrs in parallel_edges.items():
                ff_time = attrs.get("ff_time_sec", math.inf)
                state = self.network_state._states.get((u, v, key))
                if state is None:
                    continue
                
                speed_mult = state.speed_multiplier
                if speed_mult == 0.0:
                    cost = math.inf
                else:
                    # Apply ambulance-specific speed adjustments:
                    # - On normal roads: +20% speed (faster traversal)
                    # - On flooded roads: use lower of current multiplier or 0.3
                    if speed_mult >= 1.0:
                        effective_mult = min(1.0, speed_mult * 1.2)
                    else:
                        effective_mult = min(speed_mult, self.config.flood_speed_multiplier)
                    
                    cost = ff_time / effective_mult
                
                best = min(best, cost)
            return best

        # Find nearest using shortest path with ambulance-specific costs
        nearest = None
        min_distance = math.inf

        for ambulance in idle_ambulances:
            if ambulance.node_id is None:
                continue
            try:
                distance = nx.shortest_path_length(
                    graph,
                    source=ambulance.node_id,
                    target=trapped_agent_node_id,
                    weight=ambulance_cost_fn,
                )
                if distance < min_distance:
                    min_distance = distance
                    nearest = ambulance
            except nx.NetworkXNoPath:
                continue

        return nearest

    def step(self, tick: int) -> None:
        """Advance ambulance state for one simulation tick

        This method handles:
        1. Idle ambulances waiting at nodes
        2. Moving ambulances traveling toward trapped agents
        3. Evacuating ambulances completing evacuation of trapped agents

        Parameters
        ----------
        tick : int
            Current simulation tick
        #Written by Alexander
        """
        for ambulance in self.ambulances:
            if ambulance.status == AmbulanceStatus.IDLE:
                # Idle ambulance stays at current node, ready to respond
                pass

            elif ambulance.status == AmbulanceStatus.MOVING:
                # Check if ambulance has reached its target node
                if (
                    len(ambulance.route) >= 2
                    and ambulance.node_id == ambulance.route[0]
                ):
                    # Check if we've arrived at the trapped agent's location
                    target_node = self._get_target_node_for_ambulance(ambulance)
                    if ambulance.node_id == target_node:
                        # Arrived at trapped agent - start evacuation
                        self._start_evacuation(ambulance)
                # If not arrived, movement is handled by MovementEngine
                # The ambulance continues along its route

            elif ambulance.status == AmbulanceStatus.EVACUATING:
                # Progress evacuation
                progress_per_tick = 1.0 / self.config.evacuation_ticks
                ambulance.evacuation_progress += progress_per_tick

                if ambulance.evacuation_progress >= 1.0:
                    # Evacuation complete - move both to exit node
                    self._complete_evacuation(ambulance)

            elif ambulance.status == AmbulanceStatus.TRAPPED:
                # Trapped ambulance stays at current node
                pass

    def _get_target_node_for_ambulance(
        self, ambulance: Ambulance
    ) -> int | None:
        """Get the target node for an ambulance based on its current task

        For MOVING ambulances, this is the trapped agent's location.
        For EVACUATING ambulances, this is the first exit node in their route.

        Parameters
        ----------
        ambulance : Ambulance
            The ambulance to get target for

        Returns
        -------
        int | None
            Target node ID, or None if no target available
        #Written by Alexander
        """
        if ambulance.status == AmbulanceStatus.MOVING:
            # Target is the trapped agent's current location
            return ambulance.node_id

        elif ambulance.status == AmbulanceStatus.EVACUATING:
            # Target is the first exit node
            if ambulance.route and len(ambulance.route) >= 2:
                return ambulance.route[-1]  # Final node is exit

        return None

    def _start_evacuation(self, ambulance: Ambulance) -> None:
        """Start evacuating a trapped agent

        Parameters
        ----------
        ambulance : Ambulance
            The ambulance that has arrived at the trapped agent
        #Written by Alexander
        """
        if ambulance.target_agent_id is None:
            ambulance.status = AmbulanceStatus.IDLE
            return

        # Change to EVACUATING status
        ambulance.status = AmbulanceStatus.EVACUATING
        ambulance.evacuation_progress = 0.0

    def _complete_evacuation(self, ambulance: Ambulance) -> None:
        """Complete evacuation of a trapped agent

        The evacuated agent and ambulance are moved to an exit node.

        Parameters
        ----------
        ambulance : Ambulance
            The ambulance that has completed evacuation
        #Written by Alexander
        """
        if not self.exit_node_ids:
            # No exit nodes available - both stay trapped
            return

        # Send ambulance and evacuated agent to a random exit node
        exit_node = self.rng.choice(self.exit_node_ids)
        ambulance.node_id = exit_node
        ambulance.status = AmbulanceStatus.IDLE
        ambulance.target_agent_id = None
        ambulance.evacuation_progress = 0.0
        ambulance.route = []

    def deploy_ambulance_to_trapped_agent(
        self, agent_id: int, node_id: int
    ) -> bool:
        """Deploy an ambulance to rescue a trapped agent

        Parameters
        ----------
        agent_id : int
            ID of the trapped agent to rescue
        node_id : int
            Current node where the trapped agent is located

        Returns
        -------
        bool
            True if an ambulance was deployed, False otherwise
        #Written by Alexander
        """
        # Find nearest idle ambulance (uses ambulance-specific routing)
        ambulance = self.get_nearest_idle_ambulance(node_id)

        if ambulance is None:
            return False

        # Create ambulance-specific cost function for routing
        def ambulance_cost_fn(u: int, v: int, parallel_edges: dict) -> float:
            """Routing cost for ambulances with special speed rules."""
            best = math.inf
            for key, attrs in parallel_edges.items():
                ff_time = attrs.get("ff_time_sec", math.inf)
                state = self.network_state._states.get((u, v, key))
                if state is None:
                    continue
                
                speed_mult = state.speed_multiplier
                if speed_mult == 0.0:
                    cost = math.inf
                else:
                    # Apply ambulance-specific speed adjustments:
                    # - On normal roads: +20% speed (faster traversal)
                    # - On flooded roads: use lower of current multiplier or 0.3
                    if speed_mult >= 1.0:
                        effective_mult = min(1.0, speed_mult * 1.2)
                    else:
                        effective_mult = min(speed_mult, self.config.flood_speed_multiplier)
                    
                    cost = ff_time / effective_mult
                
                best = min(best, cost)
            return best

        # Create route to trapped agent using ambulance-specific costs
        graph = self.network_state._canonical.graph
        try:
            route = nx.shortest_path(
                graph,
                source=ambulance.node_id,
                target=node_id,
                weight=ambulance_cost_fn,
            )
            ambulance.route = route
        except nx.NetworkXNoPath:
            # No path available - cannot reach trapped agent
            return False

        # Check if ambulance gets trapped on the way (0.15 probability)
        if self.rng.random() < self.config.trap_probability:
            ambulance.status = AmbulanceStatus.TRAPPED
            return False

        # Deploy the ambulance
        ambulance.target_agent_id = agent_id
        ambulance.status = AmbulanceStatus.MOVING

        # Add ambulance to movement engine so it actually moves
        self._add_ambulance_to_movement(ambulance)

        return True

    def _add_ambulance_to_movement(self, ambulance: Ambulance) -> None:
        """Add an ambulance to the movement engine for physical traversal
        
        Applies ambulance-specific speed adjustments:
        - +20% speed on normal roads (speed multiplier of 1.2)
        - 0.3x speed on flooded roads

        Parameters
        ----------
        ambulance : Ambulance
            The ambulance to add to movement
        #Written by Alexander
        """
        if not ambulance.route or len(ambulance.route) < 2:
            return

        # Add to the first edge of its route
        u, v = ambulance.route[0], ambulance.route[1]
        edge_key = (u, v, 0)

        # Add to transit list with traversal time
        graph = self.network_state._canonical.graph
        attrs = graph.get_edge_data(u, v, 0)
        ff_time_sec = attrs.get("ff_time_sec", math.inf)

        state = self.network_state.get_edge_state(u, v, 0)
        
        # Apply ambulance-specific speed adjustments
        if state.speed_multiplier == 0.0:
            effective_transit_sec = math.inf
        else:
            speed_mult = state.speed_multiplier
            if speed_mult >= 1.0:
                # Normal road: +20% speed (faster traversal)
                effective_mult = min(1.0, speed_mult * 1.2)
            else:
                # Flooded road: use lower of current multiplier or 0.3
                effective_mult = min(speed_mult, self.config.flood_speed_multiplier)
            
            effective_transit_sec = ff_time_sec / effective_mult

        # Calculate ticks for traversal
        transit_ticks = math.ceil(effective_transit_sec / 5.0)  # Assuming 5s tick

        self.movement_engine.transit_list[edge_key].append(
            (ambulance, float(transit_ticks))
        )

    def try_evacuate_trapped_agents(
        self, agents_by_status: list
    ) -> dict[int, bool]:
        """Attempt to deploy ambulances to trapped agents

        Parameters
        ----------
        agents_by_status : list
            Function that returns agents filtered by status

        Returns
        -------
        dict[int, bool]
            Mapping of agent_id to whether evacuation was successful
        #Written by Alexander
        """
        results: dict[int, bool] = {}

        # Get trapped agents
        trapped_agents = [
            a for a in agents_by_status() if getattr(a, "status", None) == "TRAPPED"
        ]

        for agent in trapped_agents:
            if not hasattr(agent, "current_node_id") or agent.current_node_id is None:
                results[agent.agent_id] = False
                continue

            success = self.deploy_ambulance_to_trapped_agent(
                agent.agent_id, agent.current_node_id
            )
            results[agent.agent_id] = success

        return results


__all__ = ["AmbulanceManager"]