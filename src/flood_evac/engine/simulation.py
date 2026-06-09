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
  8. Sync + Trapped: write the new occupancy into NetworkState, and see if anyone gets trapped
  9. Metrics: grab a quick snapshot of the settled current state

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

    # contributor: Omar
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
        self.movement_engine.exit_node_ids = set(self.exit_node_ids)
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
        # Routing known-exit cache by Michael
        self._known_exit_cache: dict[tuple[int, int], list[int]] = {}

        # Written by Alexander - Ambulance manager for trapped agent evacuation
        self.ambulance_manager = ambulance_manager
        # End of Written by Alexander

        # Information-lag perception (audit 3.2): enable network-state history
        # only if some agent routes on stale info, so the no-lag default pays no
        # snapshot-copy cost.
        max_lag = max(
            (getattr(a, "information_lag_ticks", 0) for a in self.demand_layer.all_agents),
            default=0,
        )
        self.network_state.configure_history(max_lag)
    # Public API

    # contributor: Omar
    def step(self) -> "TickSnapshot":
        """Execute a full 9-phase tick sequence and return the latest snapshot
        Returns
        TickSnapshot
            Counts and metrics for the tick that just completed
        """

        # Phase 1) Time Advance
        self.current_tick += 1
        tick = self.current_tick

        # Snapshot settled end-of-previous-tick state for information-lag reads
        # (audit 3.2). No-op unless an agent uses information_lag_ticks.
        self.network_state.push_history()

        # Phase 2) Hazards
        self._apply_hazards(tick)

        # Phase 3) Interventions
        self._apply_interventions(tick)

        # Phase 4) Routing Update (reroute eligible active agents)
        self._update_routing(tick)

        # Phase 5) Demand Injection (activate agents whose departure tick arrived)
        self.demand_layer.tick_depart(tick)

        # Phase 6) Agent Routing (compute routes for all AT_NODE agents)
        self._route_activated_agents()

        # Phase 7) Movement
        self.movement_engine.step(tick)

        # Phase 7.5) Record metrics (before snapshot so queue counts are captured)
        self._metrics_collector.record_tick(tick, self.movement_engine, self.network_state)

        # Phase 8) Sync + Trapped Detection
        # (MovementEngine.step() already calls _sync_network_state, but we
        # detect trapped agents here after movement has settled for this tick)
        self._detect_trapped()

        # Written by Alexander
        if self.ambulance_manager is not None:
            self.ambulance_manager.step(tick)

        # Phase 9) Metrics
        snapshot = self._collect_metrics(tick)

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

    # writer: Omar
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

    # writer: Omar
    def is_complete(self) -> bool:
        """
        Check if we're done here
        We stop when every single agent is either EVACUATED or TRAPPED
        If there are zero agents to begin with, we just return True
        """
        return self.demand_layer.all_terminal()

    # Internal phases

    # writer: Omar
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
            elif event.impact == ImpactType.FLOOD:
                # depth-based: set water depth, derive speed from depth
                self.network_state.apply_flood_depth(edge_id, event.depth_m)
            elif event.impact == ImpactType.RECOVERY:
                # water recedes: reopen the edge (closures are not permanent)
                self.network_state.recover_edge(edge_id)

    # writer: Omar
    def _apply_interventions(self, tick: int) -> None:
        """Phase 3) Roll out any municipal interventions scheduled for this tick

        Checks the schedule for the current tick and tells the network state to 
        apply any capacity boosts, closures, or contraflow operations
        """
        intervention = self.intervention_schedule.get(tick)
        if intervention is None:
            return
        self.network_state.apply_intervention(intervention)

    # writer: Omar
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
                # An IN_TRANSIT agent has current_node_id at the edge start but
                # will arrive at the edge end. Reroute from the edge end (next
                # node in route) so the new route still has the node the agent
                # reaches, else it is wrongly marked EVACUATED on arrival.
                restore = None
                if agent.status == PacketStatus.IN_TRANSIT and agent.route:
                    if agent.current_node_id in agent.route:
                        idx = agent.route.index(agent.current_node_id)
                        if idx + 1 < len(agent.route):
                            restore = agent.current_node_id
                            agent.current_node_id = agent.route[idx + 1]

                new_route = self._compute_agent_route(agent, graph)

                if restore is not None:
                    agent.current_node_id = restore

                if new_route:
                    agent.route = new_route
                    agent.reroute_count += 1
                else:
                    # No known better route. Keep the old route and let
                    # ground-truth trapped detection decide physical trapping.
                    agent.last_reroute_reason = "reroute_failed_keep_old_route"

    # writer: Omar
    def _route_activated_agents(self) -> None:
        """Phase 6) Route AT_NODE agents and admit them onto their first edge

        Processes every AT_NODE agent each tick, not just the ones activated
        this tick: an agent whose first edge was full last tick stays AT_NODE
        and is retried here. Origin injection goes through the same storage gate
        as queue release (try_admit_to_edge), so agents wait at the origin node
        instead of piling onto a full first edge past jam density.

        If an agent cannot find a valid route to an exit, we mark it TRAPPED.
        """
        from flood_evac.models.data import PacketStatus

        graph = self.network_state._canonical.graph
        for agent in self.demand_layer.agents_by_status(PacketStatus.AT_NODE):
            if not agent.route:
                route = self._compute_agent_route(agent, graph)
                if not route:
                    # A local/perceptual route failure is not physical trapping.
                    # The agent stays at the origin/intersection and retries;
                    # _detect_trapped() below marks true no-physical-path cases.
                    agent.last_reroute_reason = "searching_for_route"
                    continue
                self._record_route_target(agent, route)
                agent.route = route

            route = agent.route
            if len(route) < 2:
                # Origin is an exit node, agent already evacuated. A one-node
                # route to a non-exit is an invalid route, not an evacuation.
                if route and route[0] in self.exit_node_ids:
                    agent.actual_exit_node_id = route[0]
                    agent.status = PacketStatus.EVACUATED
                else:
                    agent.route = []
                    agent.last_reroute_reason = "route_ended_before_exit_replan"
                continue

            # Pick the open parallel key (not always key 0) so we drive the
            # edge routing actually chose.
            best_key = self.movement_engine._best_open_key(route[0], route[1])
            if best_key is None:
                # No open edge to the next node (route via unknown/closed edge)
                agent.status = (
                    PacketStatus.EVACUATED if route[0] in self.exit_node_ids
                    else PacketStatus.TRAPPED
                )
                if agent.status == PacketStatus.EVACUATED:
                    agent.actual_exit_node_id = route[0]
                else:
                    agent.last_reroute_reason = "no_open_first_edge"
                continue

            edge_key = (route[0], route[1], best_key)
            # Origin admission gate: inject only if the first edge has room. If
            # full, the agent stays AT_NODE and is retried next tick.
            self.movement_engine.try_admit_to_edge(agent, edge_key)

    def _compute_agent_route(self, agent, graph) -> list[int]:
        # Routing/local-knowledge and known-exit route selection by Michael
        route = self.router.compute_route(
            agent,
            graph,
            self.network_state,
            self._known_exit_ids(agent),
        )
        if route:
            self._record_route_target(agent, route)
            agent.route_search_ticks = 0
            return route

        agent.route_failure_count += 1
        agent.route_search_ticks += 1
        agent.last_reroute_reason = "no_known_route"

        if not self._allows_global_route_discovery(agent):
            return []

        fallback_route = self._compute_global_fallback_route(agent, graph)
        if fallback_route:
            self._record_route_target(agent, fallback_route)
            agent.route_search_ticks = 0
            mode = getattr(agent, "route_discovery_mode", "fallback_full_graph")
            agent.last_reroute_reason = (
                "delayed_global_discovery"
                if mode == "delayed_global"
                else "known_exit_fallback"
            )
            return fallback_route
        return []

    def _allows_global_route_discovery(self, agent) -> bool:
        # Route-discovery fallback timing by Michael
        mode = getattr(agent, "route_discovery_mode", "fallback_full_graph")
        if mode == "fallback_full_graph":
            return True
        if mode == "delayed_global":
            delay = int(getattr(agent, "route_discovery_delay_ticks", 0) or 0)
            return int(getattr(agent, "route_search_ticks", 0) or 0) >= delay
        return False

    def _compute_global_fallback_route(self, agent, graph) -> list[int]:
        old_mode = getattr(agent, "route_discovery_mode", "fallback_full_graph")
        agent.route_discovery_mode = "fallback_full_graph"
        try:
            return self.router.compute_route(
                agent,
                graph,
                self.network_state,
                self.exit_node_ids,
            )
        finally:
            agent.route_discovery_mode = old_mode

    def _known_exit_ids(self, agent) -> list[int]:
        # Per-agent known-exit selection by Michael
        requested = int(getattr(agent, "known_exit_count", 0) or 0)
        if requested <= 0 or requested >= len(self.exit_node_ids):
            exits = list(self.exit_node_ids)
            agent.known_exit_node_ids = exits
            return exits

        graph = self.network_state._canonical.graph
        origin = int(agent.origin_node_id)
        cache_key = (origin, requested)
        cached = self._known_exit_cache.get(cache_key)
        if cached is not None:
            agent.known_exit_node_ids = list(cached)
            return list(cached)

        import networkx as nx

        ranked: list[tuple[float, int]] = []
        if origin in graph:
            try:
                distances = nx.single_source_dijkstra_path_length(
                    graph, origin, weight="length_m"
                )
                ranked = [
                    (float(distances[int(exit_id)]), int(exit_id))
                    for exit_id in self.exit_node_ids
                    if int(exit_id) in distances
                ]
            except (nx.NetworkXException, TypeError, ValueError):
                ranked = []

        if not ranked:
            ranked = [(math.inf, int(exit_id)) for exit_id in self.exit_node_ids]

        exits = [exit_id for _distance, exit_id in sorted(ranked)[:requested]]
        self._known_exit_cache[cache_key] = exits
        agent.known_exit_node_ids = list(exits)
        return exits

    def _record_route_target(self, agent, route: list[int]) -> None:
        target = route[-1] if route and route[-1] in self.exit_node_ids else None
        agent.target_exit_node_id = target
        if agent.initial_target_exit_node_id is None:
            agent.initial_target_exit_node_id = target

    # writer: Omar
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

    # writer: Omar
    def _detect_trapped(self) -> None:
        """Phase 9) Find any agents that physically cannot reach an exit and mark them TRAPPED

        Uses a ground-truth reachability check over open edges, not the agent's
        own route computation. An agent's imperfect information must not change
        whether it is actually trapped; perception only affects which route the
        agent chooses, not whether an escape physically exists.

        We do this after MovementEngine finishes its step so we have the most
        up-to-date picture of road blockages and spillback.
        """
        from flood_evac.models.data import PacketStatus

        active_statuses = (
            PacketStatus.AT_NODE,
            PacketStatus.IN_TRANSIT,
            PacketStatus.IN_QUEUE,
        )
        active_agents = self.demand_layer.agents_by_status(*active_statuses)
        if not active_agents:
            return

        reachable = self._nodes_that_can_reach_exit()
        for agent in active_agents:
            node = agent.current_node_id
            if node is None or node not in reachable:
                agent.status = PacketStatus.TRAPPED

    # writer: Omar
    def _nodes_that_can_reach_exit(self) -> set[int]:
        """Return the set of nodes from which some exit is reachable over open edges.

        Open edge = not closed by flood or intervention (speed_multiplier > 0
        and capacity_multiplier > 0). Computed once per tick by a reverse BFS
        from the exit nodes, so cost is O(edges) instead of one Dijkstra per
        agent.
        """
        from collections import deque

        states = self.network_state._states
        # Map each node to the nodes that have an open edge pointing into it.
        incoming: dict[int, list[int]] = {}
        for (u, v, _key), state in states.items():
            if state.speed_multiplier == 0.0 or state.capacity_multiplier == 0.0:
                continue
            incoming.setdefault(v, []).append(u)

        reachable: set[int] = set(self.exit_node_ids)
        queue = deque(self.exit_node_ids)
        while queue:
            node = queue.popleft()
            for u in incoming.get(node, ()):  # follow open edges backward
                if u not in reachable:
                    reachable.add(u)
                    queue.append(u)
        return reachable
