"""Tests for AmbulanceManager dispatch and movement.

These cover the rescue path end to end: a TRAPPED agent is detected, an idle
ambulance is dispatched, it moves edge by edge toward the agent, and on
completion the agent is freed (EVACUATED).
"""
from __future__ import annotations

from types import SimpleNamespace

import networkx as nx
import pytest

from flood_evac.ambulance.manager import AmbulanceManager
from flood_evac.config.models import AmbulanceConfig
from flood_evac.models.data import Agent, AmbulanceStatus, PacketStatus
from flood_evac.network.state import NetworkState


def _make_graph() -> nx.MultiDiGraph:
    """Bidirectional path 0 <-> 1 <-> 2. Node 2 is the exit."""
    g = nx.MultiDiGraph()
    for i in range(3):
        g.add_node(i, is_exit=(i == 2))
    pairs = [(0, 1), (1, 0), (1, 2), (2, 1)]
    for eid, (u, v) in enumerate(pairs, start=1):
        g.add_edge(
            u, v,
            key=0,
            edge_id=eid,
            length_m=100.0,
            capacity_veh_per_hour=1800.0,
            speed_kph=36.0,
            ff_time_sec=10.0,
            lanes_est=1.0,
        )
    return g


def _make_manager(agents, *, trap_probability=0.0, start_node=2):
    network_state = NetworkState(SimpleNamespace(graph=_make_graph()))
    movement_engine = SimpleNamespace(config=SimpleNamespace(tick_duration_sec=5.0))
    demand_layer = SimpleNamespace(all_agents=agents)
    config = AmbulanceConfig(
        num_ambulances=1,
        initial_node_ids=[start_node],
        evacuation_ticks=2,
        trap_probability=trap_probability,
    )
    manager = AmbulanceManager(
        config=config,
        network_state=network_state,
        movement_engine=movement_engine,
        exit_node_ids=[2],
        seed=1,
        demand_layer=demand_layer,
    )
    return manager


def test_trapped_agent_is_dispatched_moved_and_freed():
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.TRAPPED

    manager = _make_manager([agent])

    # Run the loop long enough for travel (2 edges) plus evacuation_ticks.
    for tick in range(40):
        manager.step(tick)
        if agent.status == PacketStatus.EVACUATED:
            break

    assert agent.status == PacketStatus.EVACUATED
    # Ambulance returns idle at an exit node.
    amb = manager.ambulances[0]
    assert amb.status == AmbulanceStatus.IDLE
    assert amb.node_id == 2
    assert amb.target_agent_id is None


def test_ambulance_node_advances_over_ticks():
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.TRAPPED

    manager = _make_manager([agent])
    amb = manager.ambulances[0]

    # Dispatch happens on the first step; ambulance starts at node 2.
    manager.step(0)
    assert amb.status == AmbulanceStatus.MOVING
    assert amb.node_id == 2  # not teleported to the target

    # ff_time 10s / tick 5s = 2 ticks per edge; after enough ticks it reaches 0.
    reached = False
    for tick in range(1, 15):
        manager.step(tick)
        if amb.node_id == 0 or amb.status == AmbulanceStatus.EVACUATING:
            reached = True
            break
    assert reached


def test_no_second_ambulance_sent_to_same_agent():
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.TRAPPED

    # Two ambulances available, one trapped agent.
    network_state = NetworkState(SimpleNamespace(graph=_make_graph()))
    movement_engine = SimpleNamespace(config=SimpleNamespace(tick_duration_sec=5.0))
    demand_layer = SimpleNamespace(all_agents=[agent])
    config = AmbulanceConfig(
        num_ambulances=2,
        initial_node_ids=[2, 2],
        evacuation_ticks=2,
        trap_probability=0.0,
    )
    manager = AmbulanceManager(
        config=config,
        network_state=network_state,
        movement_engine=movement_engine,
        exit_node_ids=[2],
        seed=1,
        demand_layer=demand_layer,
    )

    manager.step(0)
    busy = [a for a in manager.ambulances if a.target_agent_id == 1]
    assert len(busy) == 1
