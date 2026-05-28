"""
The SimulationEngine is the heart of the system, it runs the main 9-phase simulation loop
and ties all our core systems together:
- hazards (FloodScheduleManager)
- network state (mutable)
- demand (DemandLayer)
- routing (RoutingPolicy)
- physical flow (MovementEngine)

Here's how the 9-phase tick loop breaks down:
  1. Time Advance: bump the current tick
  2. Hazards: hit the network with any scheduled flood events
  3. Interventions: trigger any municipal interventions we have for this tick
  4. Routing Update: let eligible agents reroute
  5. Demand Injection: spawn agents and hand them their first routes
  6. Agent Routing: figure out routes for the new agents sitting at AT_NODE
  7. Movement: physically move the agents down the edges
  8. Metrics: grab a quick snapshot of the current state
  9. Sync + Trapped: write the new occupancy into NetworkState, and see if anyone gets trapped

 Design notes to keep in mind:
- `interventions` maps ticks to `InterventionConfig`s so we can stack multiple deployments over time.
- To detect if an agent is trapped, we ping the routing layer. If an agent is active (AT_NODE, IN_TRANSIT, IN_QUEUE) but can't find an exit path, they're marked TRAPPED.
- We run until `is_complete()` says everyone is either EVACUATED or TRAPPED.
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import InterventionConfig, OutputConfig, SimulationConfig
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.hazard.schedule import FloodScheduleManager
    from flood_evac.models.data import SimulationResult, TickSnapshot
    from flood_evac.network.state import NetworkState
    from flood_evac.routing.policy import RoutingPolicy
    from flood_evac.ambulance.manager import AmbulanceManager


class SimulationEngine:
    """Manages all sub-components in the 9-phase tick loop.

    Parameters
    config:
        SimulationConfig containing tick duration and the maximum allowed ticks
    network_state:
        The mutable NetworkState overlay built on top of the canonical network
    hazard_schedule:
        The manager handling incoming flood events per tick
    demand_layer:
        The layer responsible for owning and managing every agent's lifecycle
    router:
        The active routing policy (static, adaptive, or congestion-aware)
    movement_engine:
        Handles the actual physical shifting of agents along and between edges
    exit_node_ids:
        A list of node IDs that serve as valid safe zones (exits)
    intervention_schedule:
        Optional dictionary mapping a specific tick -> InterventionConfig. When
        that tick hits, we'll apply these interventions in phase 3

    Attributes
    current_tick:
        The current tick we're on (0-indexed). Starts at -1 and becomes 0 on the first step
    _snapshots:
        A growing list of TickSnapshot objects representing the metrics history
    """

    def __init__(
        self,
        config: "SimulationConfig",
        network_state: "NetworkState",
        hazard_schedule: "FloodScheduleManager",
        demand_layer: "DemandLayer",
        router: "RoutingPolicy",
        movement_engine: "MovementEngine",
        exit_node_ids: list[int],
        intervention_schedule: dict[int, "InterventionConfig"] | None = None,
        output_config: "OutputConfig | None" = None,
        ambulance_manager: AmbulanceManager | None = None,
    ) -> None:
        self.config = config
        self.network_state = network_state
        self.hazard_schedule = hazard_schedule
        self.demand_layer = demand_layer
        self.router = router
        self.movement_engine = movement_engine
        self.exit_node_ids = list(exit_node_ids)
        self.intervention_schedule: dict[int, "InterventionConfig"] = (
            intervention_schedule if intervention_schedule is not None else {}
        )
        if output_config is None:
            from flood_evac.config.models import OutputConfig
            output_config = OutputConfig()
        self.output_config = output_config

        # Starts at -1; first step() increments to 0
        self.current_tick: int = -1
        self._snapshots: list["TickSnapshot"] = []

        # Metrics collector for run-level outputs (mean_travel_time, bottleneck_edges, per_agent)
        from flood_evac.engine.metrics import MetricsCollector
        self._metrics_collector = MetricsCollector(config)
        self.godot_frames: list[dict] = []

        # Written by Alexander - Ambulance manager for trapped agent evacuation
        self.ambulance_manager = ambulance_manager
        # End of Written by Alexander
    # Public API

    def step(self) -> "TickSnapshot":
        """Execute a full 9-phase tick sequence and return the latest snapshot
        Returns
        TickSnapshot
            Counts and metrics for the tick that just completed
        """

        # Phase 1) Time Advance
        self.current_tick += 1
        tick = self.current_tick

        # Phase 2) Hazards
        self._apply_hazards(tick)

        # Phase 3) Interventions
        self._apply_interventions(tick)

        # Phase 4) Routing Update (reroute eligible active agents)
        self._update_routing(tick)

        # Phase 5) Demand Injection (activate agents whose departure tick arrived)
        newly_activated = self.demand_layer.tick_depart(tick)

        # Phase 6) Agent Routing (compute routes for all AT_NODE agents)
        self._route_activated_agents(newly_activated)

        # Phase 7) Movement
        self.movement_engine.step(tick)

        # Phase 7.5) Record metrics (before snapshot so queue counts are captured)
        self._metrics_collector.record_tick(tick, self.movement_engine, self.network_state)

        # Phase 8) Metrics
        snapshot = self._collect_metrics(tick)

         # Phase 9) Sync + Trapped Detection
        # (MovementEngine.step() already calls _sync_network_state, but we
        # detect trapped agents here after movement has settled for this tick)
        self._detect_trapped()

        # Written by Alexander
        if self.ambulance_manager is not None:
            self.ambulance_manager.step(tick)

        if self.output_config.write_godot and tick % self.output_config.godot_frame_interval == 0:
            agents_snapshot = self.movement_engine.snapshot_agent_positions(
                self.demand_layer.all_agents
            )

            # Collect ambulance positions if available
            ambulances_snapshot = []
            if self.ambulance_manager is not None:
                for ambulance in self.ambulance_manager.ambulances:
                    ambulances_snapshot.append({
                        "agent_id": ambulance.ambulance_id,
                        "status": "AMBULANCE_" + ambulance.status.name,
                        "node_id": ambulance.node_id,
                        "edge": None,
                        "progress": None,
                    })
            # End of Written by Alexander
            self.godot_frames.append({
                "tick": tick,
                "agents": agents_snapshot,
                # Written by Alexander
                "ambulances": ambulances_snapshot,
                # End of Writteb by Alexander
            })

        self._snapshots.append(snapshot)
        return snapshot

    def run(self) -> "SimulationResult":
        """Run the simulation and let it run until either the timer runs out or everyone is safe/trapped

        Returns
        SimulationResult
            The whole package: tick-by-tick logs, how long it took, and final tallies
        """
        while self.current_tick < self.config.max_ticks - 1:
            self.step()
            if self.is_complete():
                break

        return self._metrics_collector.build_result(
            self._snapshots, self.demand_layer, self.network_state
        )

    def is_complete(self) -> bool:
        """
        Check if we're done here
        We stop when every single agent is either EVACUATED or TRAPPED
        If there are zero agents to begin with, we just return True
        """
        return self.demand_layer.all_terminal()

    # Internal phases

    def _apply_hazards(self, tick: int) -> None:
        """Phase 2) Hit the network with any flood events scheduled for right now

        We offload the actual querying to the FloodScheduleManager so the engine 
        doesn't have to map out the flood schema itself
        """
        # Apply scheduled flood events to the network-layer NetworkState so
        # routing cost functions see closed/slowed edges correctly.
        events = self.hazard_schedule.get_events_at_tick(tick)
        for event in events:
            # Map flood event into network_state by edge_id
            edge_id = event.edge_id
            if edge_id not in self.network_state._edge_id_to_key:
                # Edge not in network (e.g. stochastic event on non-canonical id)
                continue
            u, v, key = self.network_state._edge_id_to_key[edge_id]
            from flood_evac.config.models import ImpactType
            if event.impact == ImpactType.CLOSED:
                self.network_state.set_speed_multiplier(u, v, key, 0.0)
                self.network_state.set_capacity_multiplier(u, v, key, 0.0)
            elif event.impact == ImpactType.SPEED_REDUCTION:
                self.network_state.set_speed_multiplier(u, v, key, event.factor)
            elif event.impact == ImpactType.CAPACITY_REDUCTION:
                self.network_state.set_capacity_multiplier(u, v, key, event.factor)

    def _apply_interventions(self, tick: int) -> None:
        """Phase 3) Roll out any municipal interventions scheduled for this tick

        Checks the schedule for the current tick and tells the network state to 
        apply any capacity boosts, closures, or contraflow operations
        """
        intervention = self.intervention_schedule.get(tick)
        if intervention is None:
            return
        self.network_state.apply_intervention(intervention)

    def _update_routing(self, tick: int) -> None:
        """Phase 4) Check if active agents need to find a new route

        Only agents actually on the road (IN_TRANSIT or IN_QUEUE) are considered here
        Agents still waiting get their routes in Phase 6, and anyone EVACUATED or TRAPPED is done
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        active_statuses = {PacketStatus.IN_TRANSIT, PacketStatus.IN_QUEUE}
        for agent in self.demand_layer.agents_by_status(*active_statuses):
            # Rerouting_willingness probability gate
            rng = random.Random(agent.agent_id + tick + 1000)
            if rng.random() > getattr(agent, "rerouting_willingness", 1.0):
                continue

            if self.router.should_reroute(agent, graph, self.network_state, tick):
                new_route = self.router.compute_route(
                    agent, graph, self.network_state, self.exit_node_ids
                )
                if new_route:
                    agent.route = new_route
                else:
                    # No exit reachable, mark trapped
                    agent.status = PacketStatus.TRAPPED

    def _route_activated_agents(self, agents: list) -> None:
        """Phase 6) Figure out routes for the brand new agents that just hit AT_NODE

        If an agent absolutely cannot find a valid route to an exit, we mark them TRAPPED immediately
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        for agent in agents:
            route = self.router.compute_route(
                agent, graph, self.network_state, self.exit_node_ids
            )
            if route:
                agent.route = route
                # Place agent onto the first edge of its route
                if len(route) >= 2:
                    edge_key = (route[0], route[1], 0)
                    if edge_key in self.movement_engine.transit_list:
                        self.movement_engine.add_agent_to_edge(agent, edge_key)
                    else:
                        # Edge not in movement engine (e.g. route goes via unknown edge)
                        agent.status = PacketStatus.EVACUATED if route[0] in self.exit_node_ids else PacketStatus.TRAPPED
                else:
                    # Origin is an exit node, agent already evacuated
                    agent.status = PacketStatus.EVACUATED
            else:
                agent.status = PacketStatus.TRAPPED

    def _collect_metrics(self, tick: int) -> "TickSnapshot":
        """Phase 8) Tally up how many agents are in each status right now

        Returns
        TickSnapshot
            A snapshot containing the headcounts for all active and terminal statuses
        """
        from flood_evac.models.data import PacketStatus, TickSnapshot

        agents = self.demand_layer.all_agents
        counts = {s: 0 for s in PacketStatus}
        for a in agents:
            counts[a.status] += 1

        return TickSnapshot(
            tick=tick,
            waiting=counts[PacketStatus.WAITING],
            at_node=counts[PacketStatus.AT_NODE],
            in_transit=counts[PacketStatus.IN_TRANSIT],
            in_queue=counts[PacketStatus.IN_QUEUE],
            evacuated=counts[PacketStatus.EVACUATED],
            trapped=counts[PacketStatus.TRAPPED],
        )

    def _detect_trapped(self) -> None:
        """Phase 9) Find any agents that can't escape and mark them TRAPPED

        We look at anyone who is still active (AT_NODE, IN_TRANSIT, IN_QUEUE)
        If we ask `compute_route()` for a path and it comes up empty, they are officially TRAPPED
        
        Note: We do this after MovementEngine finishes its step so we have the most
        up-to-date picture of road blockages and spillback
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        active_statuses = (
            PacketStatus.AT_NODE,
            PacketStatus.IN_TRANSIT,
            PacketStatus.IN_QUEUE,
        )
        active_agents = self.demand_layer.agents_by_status(*active_statuses)
        if not active_agents:
            return

        blocked_edge_keys = {
            edge_key
            for edge_key, state in self.network_state._states.items()
            if state.speed_multiplier == 0.0 or state.capacity_multiplier == 0.0
        }
        agents_needing_check = [
            agent for agent in active_agents
            if not agent.route or self._route_uses_blocked_edge(agent, blocked_edge_keys)
        ]

        for agent in agents_needing_check:
            route = self.router.compute_route(
                agent, graph, self.network_state, self.exit_node_ids
            )
            if not route:
                agent.status = PacketStatus.TRAPPED

    @staticmethod
    def _route_uses_blocked_edge(agent, blocked_edge_keys: set[tuple[int, int, int]]) -> bool:
        """Return true when an agent's remaining route crosses a blocked edge."""
        if not blocked_edge_keys or not agent.route or len(agent.route) < 2:
            return False

        start_index = 0
        if agent.current_node_id in agent.route:
            start_index = agent.route.index(agent.current_node_id)

        for index in range(start_index, len(agent.route) - 1):
            if (agent.route[index], agent.route[index + 1], 0) in blocked_edge_keys:
                return True
        return False
