"""
SimulationEngine: orchestrates all sub-components in the 9-phase tick loop.

The engine integrates:
- FloodScheduleManager (HAZARD phase)
- NetworkState (mutable road network state)
- DemandLayer (agent lifecycle and departure management)
- RoutingPolicy (route computation and rerouting decisions)
- MovementEngine (physical movement of agents along edges)

9-phase tick loop:
  1. Time Advance       -- increment current tick
  2. Hazards            -- apply flood events scheduled for this tick
  3. Interventions      -- apply municipal interventions at designated ticks
  4. Routing Update     -- trigger rerouting for eligible agents
  5. Demand Injection   -- activate departing agents and assign initial routes
  6. Agent Routing      -- compute routes for newly activated agents (AT_NODE)
  7. Movement           -- advance agents along edges (MovementEngine.step)
  8. Metrics            -- snapshot aggregate counts
  9. Sync + Trapped     -- push occupancy to NetworkState; detect trapped agents

Design notes:
- interventions is an optional dict mapping tick -> InterventionConfig so that
  multiple intervention schedules can be applied at different ticks.
- Trapped detection queries routing layer for path existence. Agents at any
  active status (AT_NODE, IN_TRANSIT, IN_QUEUE) with no exit path are TRAPPED.
- is_complete() returns True when all agents are terminal (EVACUATED or TRAPPED).
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import InterventionConfig, SimulationConfig
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.hazard.schedule import FloodScheduleManager
    from flood_evac.models.data import SimulationResult, TickSnapshot
    from flood_evac.network.state import NetworkState
    from flood_evac.routing.policy import RoutingPolicy


class SimulationEngine:
    """Orchestrates all sub-components in the 9-phase tick loop.

    Parameters
    ----------
    config:
        SimulationConfig with tick_duration_sec and max_ticks.
    network_state:
        Mutable NetworkState overlay over the canonical network.
    hazard_schedule:
        FloodScheduleManager providing per-tick flood events.
    demand_layer:
        DemandLayer owning all Agent objects.
    router:
        RoutingPolicy implementation (static, adaptive, congestion-aware).
    movement_engine:
        MovementEngine managing physical agent movement across edges.
    exit_node_ids:
        List of node IDs representing valid evacuation exits.
    intervention_schedule:
        Optional dict mapping tick (int) -> InterventionConfig. Interventions
        are applied at the designated tick in phase 3 of the loop.

    Attributes
    ----------
    current_tick:
        Current simulation tick (0-indexed). Starts at -1 and increments to 0
        at the first call to step().
    _snapshots:
        List of TickSnapshot objects collected each tick.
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

        # Starts at -1; first step() increments to 0
        self.current_tick: int = -1
        self._snapshots: list["TickSnapshot"] = []

        # Metrics collector for OUT-02 (mean_travel_time, bottleneck_edges)
        from flood_evac.engine.metrics import MetricsCollector
        self._metrics_collector = MetricsCollector(config)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def step(self) -> "TickSnapshot":
        """Execute one complete 9-phase tick and return the tick snapshot.

        Returns
        -------
        TickSnapshot
            Aggregate packet counts for the completed tick.
        """
        from flood_evac.models.data import TickSnapshot

        # Phase 1: Time Advance
        self.current_tick += 1
        tick = self.current_tick

        # Phase 2: Hazards
        self._apply_hazards(tick)

        # Phase 3: Interventions
        self._apply_interventions(tick)

        # Phase 4: Routing Update (reroute eligible active agents)
        self._update_routing(tick)

        # Phase 5: Demand Injection (activate agents whose departure tick arrived)
        newly_activated = self.demand_layer.tick_depart(tick)

        # Phase 6: Agent Routing (compute routes for all AT_NODE agents)
        self._route_activated_agents(newly_activated)

        # Phase 7: Movement
        self.movement_engine.step()

        # Phase 7.5: Record metrics (before snapshot so queue counts are captured)
        self._metrics_collector.record_tick(tick, self.movement_engine, self.network_state)

        # Phase 8: Metrics
        snapshot = self._collect_metrics(tick)

        # Phase 9: Sync + Trapped Detection
        # (MovementEngine.step() already calls _sync_network_state, but we
        # detect trapped agents here after movement has settled for this tick)
        self._detect_trapped()

        self._snapshots.append(snapshot)
        return snapshot

    def run(self) -> "SimulationResult":
        """Run the simulation until max_ticks or all agents reach a terminal state.

        Returns
        -------
        SimulationResult
            Full output including per-tick snapshots, clearance time, and totals.
        """
        while self.current_tick < self.config.max_ticks - 1:
            self.step()
            if self.is_complete():
                break

        return self._metrics_collector.build_result(
            self._snapshots, self.demand_layer, self.network_state
        )

    def is_complete(self) -> bool:
        """Return True when all agents have reached a terminal state.

        Terminal states are EVACUATED and TRAPPED. An empty demand layer
        (no agents) counts as complete (vacuous truth).
        """
        return self.demand_layer.all_terminal()

    # ------------------------------------------------------------------
    # Internal phases
    # ------------------------------------------------------------------

    def _apply_hazards(self, tick: int) -> None:
        """Phase 2: Apply flood events scheduled for tick to NetworkState.

        Delegates to hazard.schedule.FloodScheduleManager to avoid coupling
        the engine to the specific flood event schema.
        """
        # The hazard schedule operates on the hazard-layer NetworkState
        # (flood_evac.hazard.state.NetworkState). The movement engine and
        # routing use the network-layer NetworkState (flood_evac.network.state).
        # We mirror flood events into the network-layer NetworkState so that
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
        """Phase 3: Apply municipal interventions scheduled at this tick.

        Reads intervention_schedule[tick] and delegates to
        NetworkState.apply_intervention() for capacity boosts, closures,
        and contraflow operations.
        """
        intervention = self.intervention_schedule.get(tick)
        if intervention is None:
            return
        self.network_state.apply_intervention(intervention)

    def _update_routing(self, tick: int) -> None:
        """Phase 4: Trigger rerouting for active agents whose router says yes.

        Only agents in IN_TRANSIT or IN_QUEUE are candidates for rerouting —
        WAITING and AT_NODE agents receive routes in phase 6. EVACUATED and
        TRAPPED agents are terminal.
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        active_statuses = {PacketStatus.IN_TRANSIT, PacketStatus.IN_QUEUE}
        for agent in self.demand_layer.agents_by_status(*active_statuses):
            # DEM-03 / RTE-05: rerouting_willingness probability gate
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
                    # No exit reachable — mark trapped
                    agent.status = PacketStatus.TRAPPED

    def _route_activated_agents(self, agents: list) -> None:
        """Phase 6: Compute routes for AT_NODE agents activated this tick.

        Agents with no valid route are immediately marked TRAPPED.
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
                    # Origin IS an exit node — agent already evacuated
                    agent.status = PacketStatus.EVACUATED
            else:
                agent.status = PacketStatus.TRAPPED

    def _collect_metrics(self, tick: int) -> "TickSnapshot":
        """Phase 8: Aggregate agent counts by status into a TickSnapshot.

        Returns
        -------
        TickSnapshot
            Counts of agents at each PacketStatus for this tick.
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
        """Phase 9 (trapped component): Mark agents with no exit path as TRAPPED.

        Active statuses checked: AT_NODE, IN_TRANSIT, IN_QUEUE.
        For each agent, compute_route() is called. An empty result means no
        viable path exists and the agent is immediately marked TRAPPED.

        This method runs after MovementEngine.step() so that the network state
        reflects the current occupancy (spillback may affect routing costs).
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        active_statuses = (
            PacketStatus.AT_NODE,
            PacketStatus.IN_TRANSIT,
            PacketStatus.IN_QUEUE,
        )
        for agent in self.demand_layer.agents_by_status(*active_statuses):
            route = self.router.compute_route(
                agent, graph, self.network_state, self.exit_node_ids
            )
            if not route:
                agent.status = PacketStatus.TRAPPED
