from __future__ import annotations

from types import SimpleNamespace

import networkx as nx

from flood_evac.config.models import DemandConfig, DemandEntry, RoutingConfig, SimulationConfig
from flood_evac.demand.layer import DemandLayer
from flood_evac.engine.movement import MovementEngine
from flood_evac.engine.simulation import SimulationEngine
from flood_evac.hazard.schedule import FloodScheduleManager
from flood_evac.models.data import Agent, PacketStatus
from flood_evac.network.state import NetworkState
from flood_evac.routing.factory import build_router
from flood_evac.visualization.replay.recorder import ReplayRecorder


def _make_graph_with_dynamic_edge() -> nx.MultiDiGraph:
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=0.0, y=0.0)
    graph.add_node(2, x=10.0, y=0.0)
    graph.add_node(3, x=20.0, y=0.0)
    graph.add_edge(
        1,
        2,
        key=0,
        edge_id=101,
        length_m=50.0,
        ff_time_sec=5.0,
        speed_kph=36.0,
        highway="primary",
        lanes_est=1.0,
        capacity_veh_per_hour=1800.0,
    )
    graph.add_edge(
        2,
        3,
        key=0,
        length_m=60.0,
        ff_time_sec=6.0,
        speed_kph=36.0,
        highway="emergency",
        lanes_est=1.0,
        capacity_veh_per_hour=900.0,
    )
    return graph


def test_replay_recorder_captures_edge_and_packet_frames_with_synthetic_ids():
    graph = _make_graph_with_dynamic_edge()
    canonical = SimpleNamespace(graph=graph)
    network_state = NetworkState(canonical)
    movement_engine = MovementEngine(network_state, SimulationConfig(tick_duration_sec=5.0, max_ticks=10))

    transit_agent = Agent(
        agent_id=10,
        origin_node_id=1,
        num_vehicles=3,
        departure_tick=0,
        route=[1, 2],
    )
    transit_agent.current_node_id = 1
    movement_engine.add_agent_to_edge(transit_agent, (1, 2, 0))

    queued_agent = Agent(
        agent_id=20,
        origin_node_id=2,
        num_vehicles=2,
        departure_tick=0,
        route=[2, 3],
        status=PacketStatus.IN_QUEUE,
    )
    movement_engine.queue_list[(2, 3, 0)].append(queued_agent)
    movement_engine._sync_network_state()

    recorder = ReplayRecorder()
    recorder.record_tick(
        tick=0,
        network_state=network_state,
        movement_engine=movement_engine,
        demand_layer=SimpleNamespace(all_agents=[transit_agent, queued_agent]),
    )

    assert len(recorder.edge_state_frames) == 2
    edge_ids = {frame.edge_id for frame in recorder.edge_state_frames}
    assert 101 in edge_ids
    assert any(edge_id < 0 for edge_id in edge_ids)

    packet_frames = sorted(recorder.packet_state_frames, key=lambda frame: frame.agent_id)
    assert packet_frames[0].edge_id == 101
    assert packet_frames[0].remaining_ticks == 1.0
    assert packet_frames[1].remaining_ticks == 0.0
    assert packet_frames[1].current_node_id == 3
    assert packet_frames[1].edge_id is not None


def test_simulation_engine_records_replay_frames_when_recorder_is_attached():
    graph = nx.MultiDiGraph()
    graph.add_node(0, x=0.0, y=0.0)
    graph.add_node(1, x=10.0, y=0.0)
    graph.add_node(2, x=20.0, y=0.0)
    graph.add_edge(
        0,
        1,
        key=0,
        edge_id=1,
        length_m=100.0,
        capacity_veh_per_hour=1800.0,
        speed_kph=36.0,
        ff_time_sec=10.0,
        lanes_est=1.0,
    )
    graph.add_edge(
        1,
        2,
        key=0,
        edge_id=2,
        length_m=100.0,
        capacity_veh_per_hour=1800.0,
        speed_kph=36.0,
        ff_time_sec=10.0,
        lanes_est=1.0,
    )

    canonical = SimpleNamespace(graph=graph)
    network_state = NetworkState(canonical)
    sim_config = SimulationConfig(tick_duration_sec=5.0, max_ticks=10)
    demand_layer = DemandLayer(
        DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]),
        seed=42,
    )
    movement_engine = MovementEngine(network_state, sim_config)
    router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=sim_config.tick_duration_sec)
    recorder = ReplayRecorder()

    engine = SimulationEngine(
        config=sim_config,
        network_state=network_state,
        hazard_schedule=FloodScheduleManager([]),
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=[2],
        replay_recorder=recorder,
    )

    engine.step()

    assert any(frame.tick == 0 for frame in recorder.edge_state_frames)
    assert any(frame.tick == 0 for frame in recorder.packet_state_frames)
    assert len(recorder.edge_key_to_id) == 2
