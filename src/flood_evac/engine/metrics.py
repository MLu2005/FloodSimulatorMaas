"""
MetricsCollector for the flood evacuation simulation engine.

Collects per-tick data during simulation and computes run-level metrics
for SimulationResult (OUT-02): mean_travel_time, bottleneck_edges, agent_exposure.

Usage by SimulationEngine:
    collector = MetricsCollector(config)
    # each tick:
    collector.record_tick(tick, demand_layer, movement_engine)
    # after run:
    result = collector.build_result(snapshots, demand_layer)

Deferred (v2 scope):
- Histogram outputs for travel time distribution
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import SimulationConfig
    from flood_evac.demand.layer import DemandLayer
    from flood_evac.engine.movement import MovementEngine
    from flood_evac.models.data import SimulationResult, TickSnapshot


class MetricsCollector:
    """Accumulates per-tick data and computes run-level metrics.

    Args:
        config: SimulationConfig providing tick_duration_sec.
    """

    def __init__(self, config: "SimulationConfig") -> None:
        self._config = config
        # edge_key -> max queue count observed across all ticks
        self._max_queue: dict[tuple[int, int, int], int] = {}
        # agent_id -> ticks spent on closed/flood-affected edges
        self._agent_exposure: dict[int, int] = {}

    def record_tick(
        self,
        tick: int,
        movement_engine: "MovementEngine",
        network_state=None,
    ) -> None:
        """Record per-tick metrics. Call once per tick after Phase 7 (Movement).

        Args:
            tick: Current simulation tick.
            movement_engine: MovementEngine with current transit_list / queue_list.
        """
        for edge_key, q_list in movement_engine.queue_list.items():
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
            for edge_key, transit in movement_engine.transit_list.items():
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

    def build_result(
        self,
        snapshots: "list[TickSnapshot]",
        demand_layer: "DemandLayer",
        network_state,
    ) -> "SimulationResult":
        """Compute final SimulationResult from accumulated data.

        Args:
            snapshots: All per-tick TickSnapshot objects from the engine.
            demand_layer: DemandLayer with all agents and their final statuses.
            network_state: NetworkState for edge_id lookups.

        Returns:
            Fully-populated SimulationResult.
        """
        from flood_evac.models.data import PacketStatus, SimulationResult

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

        # Mean travel time: average ticks from actual departure to evacuation
        # Approximated as: if clearance_tick is known, use it as a proxy.
        # Precise per-agent tracking would require recording departure tick separately.
        mean_travel_time: float | None = None
        if total_evacuated > 0 and clearance_tick is not None:
            # Average departure tick (base + delay)
            avg_departure = sum(
                a.departure_tick + a.departure_delay for a in agents
            ) / total
            travel_ticks = clearance_tick - avg_departure
            mean_travel_time = max(0.0, travel_ticks * self._config.tick_duration_sec)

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

        return SimulationResult(
            snapshots=list(snapshots),
            clearance_time=clearance_tick,
            total_evacuated=total_evacuated,
            total_trapped=total_trapped,
            mean_travel_time=mean_travel_time,
            bottleneck_edges=bottleneck_edges,
            agent_exposure=dict(self._agent_exposure),
        )
