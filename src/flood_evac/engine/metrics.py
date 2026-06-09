"""
The Metrics Collector

This runs in the background during the simulation, taking notes every tick
When the simulation finishes, it crunches the numbers to give us the final run-level metrics
like mean travel time, which edges were the worst bottlenecks, and how many agents
actually had to drive through flooded areas

Usage :
    collector = MetricsCollector(config)
    collector.record_tick(...) # Call this every tick
    result = collector.build_result(...) # Call this at the very end
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import SimulationConfig
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.models.data import SimulationResult, TickSnapshot


class MetricsCollector:
    """
    Gathers data tick-by-tick and builds the final simulation results

    Args:
        config: We just need this to know how long a tick is (tick_duration_sec)
    """

    # writer: Omar
    def __init__(self, config: "SimulationConfig") -> None:
        self._config = config
        # edge_key -> max queue count observed across all ticks
        self._max_queue: dict[tuple[int, int, int], int] = {}
        # agent_id -> ticks spent on closed/flood-affected edges
        self._agent_exposure: dict[int, int] = {}

    # writer: Omar
    def record_tick(
        self,
        tick: int,
        movement_engine: "MovementEngine",
        network_state=None,
    ) -> None:
        """
        Jot down the metrics for the current tick
        
        This happens right after the Movement phase, so we can see exactly who is stuck
        in queues and who is driving through flood zones

        Args:
            tick: The current simulation tick number
            movement_engine: The engine holding the live transit and queue lists
        """
        active_queue_edges = getattr(
            movement_engine,
            "_active_queue_edges",
            movement_engine.queue_list.keys(),
        )
        for edge_key in list(active_queue_edges):
            q_list = movement_engine.queue_list[edge_key]
            attributed_counts: dict[tuple[int, int, int], int] = {}
            for agent in q_list:
                bottleneck_key = edge_key
                _, current_node, _ = edge_key
                if current_node in agent.route:
                    current_idx = agent.route.index(current_node)
                    if current_idx + 1 < len(agent.route):
                        next_node = agent.route[current_idx + 1]
                        candidate_key = (current_node, next_node, 0)
                        if candidate_key in movement_engine.queue_list:
                            bottleneck_key = candidate_key
                attributed_counts[bottleneck_key] = (
                    attributed_counts.get(bottleneck_key, 0) + agent.num_vehicles
                )

            for attributed_key, queue_count in attributed_counts.items():
                prev = self._max_queue.get(attributed_key, 0)
                if queue_count > prev:
                    self._max_queue[attributed_key] = queue_count

        if network_state is not None:
            active_transit_edges = getattr(
                movement_engine,
                "_active_transit_edges",
                movement_engine.transit_list.keys(),
            )
            for edge_key in list(active_transit_edges):
                transit = movement_engine.transit_list[edge_key]
                u, v, key = edge_key
                state = network_state.get_edge_state(u, v, key)
                if (
                    state.speed_multiplier == 0.0
                    or state.capacity_multiplier == 0.0
                ):
                    for agent, _ in transit:
                        self._agent_exposure[agent.agent_id] = (
                            self._agent_exposure.get(agent.agent_id, 0) + 1
                        )

            # Agents stranded this tick by an edge flooding closed left transit
            # already, but they were on the flooded edge, so count their exposure.
            for agents in getattr(movement_engine, "last_stranded", {}).values():
                for agent in agents:
                    self._agent_exposure[agent.agent_id] = (
                        self._agent_exposure.get(agent.agent_id, 0) + 1
                    )

    # writer: Omar
    def build_result(
        self,
        snapshots: "list[TickSnapshot]",
        demand_layer: "DemandLayer",
        network_state,
    ) -> "SimulationResult":
        """
        Crunch all the accumulated tick data into a final SimulationResult

        Args:
            snapshots: Every single TickSnapshot captured during the run
            demand_layer: The demand layer containing all agents and their final states
            network_state: The network state so we can look up edge IDs

        Returns:
            The final, calculated SimulationResult
        """
        from flood_evac.models.data import AgentResult, PacketStatus, SimulationResult

        agents = demand_layer.all_agents

        # Clearance time: first tick where evacuated + trapped == total agents
        total = len(agents)
        clearance_tick: int | None = None
        for snap in snapshots:
            if total > 0 and snap.evacuated + snap.trapped == total:
                clearance_tick = snap.tick
                break

        # Total evacuated / trapped counts
        total_evacuated = sum(1 for a in agents if a.status == PacketStatus.EVACUATED)
        total_trapped = sum(1 for a in agents if a.status == PacketStatus.TRAPPED)

        # Build per-agent result list
        per_agent: list[AgentResult] = []
        for a in agents:
            # route_length_m: sum of length_m for each edge in agent's planned route
            route_length = 0.0
            graph = network_state._canonical.graph
            for i in range(len(a.route) - 1):
                u, v = a.route[i], a.route[i + 1]
                edata = graph.get_edge_data(u, v, 0)
                if edata:
                    route_length += edata.get("length_m", 0.0)

            # travel_time_sec: (arrival_tick - effective_departure) * tick_duration_sec
            travel_time: float | None = None
            if a.status == PacketStatus.EVACUATED and getattr(a, "arrival_tick", None) is not None:
                effective_departure = a.departure_tick + getattr(a, "departure_delay", 0)
                travel_time = (a.arrival_tick - effective_departure) * self._config.tick_duration_sec

            per_agent.append(AgentResult(
                agent_id=a.agent_id,
                origin_node=a.origin_node_id,
                departure_tick=a.departure_tick,
                arrival_tick=getattr(a, "arrival_tick", None),
                status=a.status,
                route_length_m=route_length,
                travel_time_sec=travel_time,
                exposure_ticks=self._agent_exposure.get(a.agent_id, 0),
                num_vehicles=a.num_vehicles,
                departure_delay=getattr(a, "departure_delay", 0),
                effective_departure_tick=a.departure_tick + getattr(a, "departure_delay", 0),
                compliance_rate=getattr(a, "compliance_rate", 1.0),
                information_access=getattr(a, "information_access", 1.0),
                rerouting_willingness=getattr(a, "rerouting_willingness", 1.0),
                vehicle_type=getattr(a, "vehicle_type", "car"),
                risk_tolerance=getattr(a, "risk_tolerance", 0.5),
                max_flood_depth_crossable=getattr(a, "max_flood_depth_crossable", 0.3),
                evacuation_order_adherence=getattr(a, "evacuation_order_adherence", 1.0),
                local_knowledge=getattr(a, "local_knowledge", 0.3),
                known_exit_count=len(getattr(a, "known_exit_node_ids", []) or []),
                initial_target_exit_node=getattr(a, "initial_target_exit_node_id", None),
                target_exit_node=getattr(a, "target_exit_node_id", None),
                actual_exit_node=getattr(a, "actual_exit_node_id", None),
                reroute_count=getattr(a, "reroute_count", 0),
                last_reroute_reason=getattr(a, "last_reroute_reason", ""),
                lookahead_edges=getattr(a, "lookahead_edges", 0),
                route_discovery_mode=getattr(a, "route_discovery_mode", "fallback_full_graph"),
                route_discovery_delay_ticks=getattr(a, "route_discovery_delay_ticks", 0),
                route_search_ticks=getattr(a, "route_search_ticks", 0),
                route_failure_count=getattr(a, "route_failure_count", 0),
                panic_level=getattr(a, "panic_level", 0.2),
                household_size=getattr(a, "household_size", 1),
            ))

        # Mean travel time computed from per-agent arrival ticks
        evacuated_times = [
            ar.travel_time_sec
            for ar in per_agent
            if ar.travel_time_sec is not None
        ]
        mean_travel_time: float | None = (
            sum(evacuated_times) / len(evacuated_times)
            if evacuated_times
            else None
        )

        # Bottleneck edges: sorted by max queue count descending → return edge_ids
        bottleneck_edges: list[int] = []
        if self._max_queue:
            sorted_keys = sorted(
                self._max_queue.items(), key=lambda kv: kv[1], reverse=True
            )
            # Resolve edge_key → edge_id via reverse map
            key_to_id: dict[tuple[int, int, int], int] = {}
            if hasattr(network_state, "_edge_id_to_key"):
                key_to_id = {v: k for k, v in network_state._edge_id_to_key.items()}

            for edge_key, _ in sorted_keys:
                eid = key_to_id.get(edge_key)
                if eid is not None:
                    bottleneck_edges.append(eid)

        # === NEW: Compute gridlock metrics ===
        gridlock_onset_tick: int | None = None
        max_queue_ratio = 0.0
        
        for snap in snapshots:
            # Calculate active agents (not yet evacuated/trapped)
            active = snap.at_node + snap.in_transit + snap.in_queue
            if active > 0:
                queue_ratio = snap.in_queue / active
                
                # Track max queue ratio
                if queue_ratio > max_queue_ratio:
                    max_queue_ratio = queue_ratio
                
                # Detect gridlock onset (>30% in queue)
                if gridlock_onset_tick is None and snap.in_queue > 0.3 * active:
                    gridlock_onset_tick = snap.tick
        
        return SimulationResult(
            snapshots=list(snapshots),
            clearance_time=clearance_tick,
            total_evacuated=total_evacuated,
            total_trapped=total_trapped,
            mean_travel_time=mean_travel_time,
            bottleneck_edges=bottleneck_edges,
            agent_exposure=dict(self._agent_exposure),
            
            # NEW RQ3 fields
            gridlock_onset_tick=gridlock_onset_tick,
            max_queue_ratio=max_queue_ratio,
            
            per_agent=per_agent,
        )
