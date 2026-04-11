from __future__ import annotations

from flood_evac.visualization.replay.identity import EdgeIdentityRegistry
from flood_evac.visualization.schemas import EdgeStateFrameRecord, PacketStateFrameRecord


class ReplayRecorder:
    """
    Collect per-tick replay frames without coupling the engine to a renderer.
    """

    def __init__(self) -> None:
        self._edge_ids = EdgeIdentityRegistry()
        self.edge_state_frames: list[EdgeStateFrameRecord] = []
        self.packet_state_frames: list[PacketStateFrameRecord] = []

    @property
    def edge_key_to_id(self) -> dict[tuple[int, int, int], int]:
        return self._edge_ids.edge_key_to_id

    def record_tick(self, *, tick: int, network_state, movement_engine, demand_layer) -> None:
        graph = network_state._canonical.graph
        self._edge_ids.ensure_graph(graph)

        self.edge_state_frames.extend(
            self._build_edge_state_frames(tick=tick, network_state=network_state)
        )
        self.packet_state_frames.extend(
            self._build_packet_state_frames(
                tick=tick,
                network_state=network_state,
                movement_engine=movement_engine,
                demand_layer=demand_layer,
            )
        )

    def _build_edge_state_frames(self, *, tick: int, network_state) -> list[EdgeStateFrameRecord]:
        frames: list[EdgeStateFrameRecord] = []

        for edge_key, state in sorted(network_state._states.items()):
            if (
                state.occupancy == 0
                and state.queue_count == 0
                and state.speed_multiplier == 1.0
                and state.capacity_multiplier == 1.0
            ):
                continue

            edge_id = self._edge_ids.get_edge_id(edge_key)
            frames.append(
                EdgeStateFrameRecord(
                    tick=tick,
                    edge_id=edge_id,
                    occupancy=state.occupancy,
                    queue_count=state.queue_count,
                    speed_multiplier=state.speed_multiplier,
                    capacity_multiplier=state.capacity_multiplier,
                    is_closed=state.speed_multiplier == 0.0,
                )
            )

        return frames

    def _build_packet_state_frames(
        self,
        *,
        tick: int,
        network_state,
        movement_engine,
        demand_layer,
    ) -> list[PacketStateFrameRecord]:
        location_by_agent_id: dict[int, dict[str, int | float | None]] = {}

        for edge_key, transit_agents in sorted(movement_engine.transit_list.items()):
            edge_id = self._edge_ids.get_edge_id(edge_key)
            for agent, remaining_ticks in transit_agents:
                location_by_agent_id[int(agent.agent_id)] = {
                    "edge_id": edge_id,
                    "remaining_ticks": float(remaining_ticks),
                    "current_node_id": agent.current_node_id,
                }

        for edge_key, queued_agents in sorted(movement_engine.queue_list.items()):
            edge_id = self._edge_ids.get_edge_id(edge_key)
            downstream_node = int(edge_key[1])
            for agent in queued_agents:
                location_by_agent_id[int(agent.agent_id)] = {
                    "edge_id": edge_id,
                    "remaining_ticks": 0.0,
                    "current_node_id": downstream_node,
                }

        frames: list[PacketStateFrameRecord] = []
        for agent in sorted(demand_layer.all_agents, key=lambda item: int(item.agent_id)):
            location = location_by_agent_id.get(int(agent.agent_id), {})
            frames.append(
                PacketStateFrameRecord(
                    tick=tick,
                    agent_id=int(agent.agent_id),
                    status=agent.status.name,
                    num_vehicles=int(agent.num_vehicles),
                    current_node_id=location.get("current_node_id", agent.current_node_id),
                    edge_id=location.get("edge_id"),
                    remaining_ticks=location.get("remaining_ticks"),
                )
            )

        return frames
