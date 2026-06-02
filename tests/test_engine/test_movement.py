

import pytest


def test_movement_engine_initializes(movement_engine, network_state):
    # The fixture initializes MovementEngine properly
    assert len(movement_engine.transit_list) == len(network_state._states)
    assert len(movement_engine.queue_list) == len(network_state._states)
    assert len(movement_engine.flow_credits) == len(network_state._states)
    
    # Check that 0->1 and 1->2 are present as keys
    edge_0_1 = (0, 1, 0)
    assert edge_0_1 in movement_engine.transit_list
    assert movement_engine.flow_credits[edge_0_1] == 0.0

def test_advance_transit_time(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus
    
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[1, 2])
    agent.current_node_id = 1
    edge_0_1 = (0, 1, 0)
    
    # 0->1 ff_time=10s, tick=5s. Should take 2 ticks
    movement_engine.add_agent_to_edge(agent, edge_0_1)
    
    assert agent.status == PacketStatus.IN_TRANSIT
    assert len(movement_engine.transit_list[edge_0_1]) == 1
    
    movement_engine._advance_transit()
    assert agent.status == PacketStatus.IN_TRANSIT
    assert len(movement_engine.queue_list[edge_0_1]) == 0
    
    movement_engine._advance_transit()
    assert agent.status == PacketStatus.IN_QUEUE
    assert len(movement_engine.transit_list[edge_0_1]) == 0
    assert len(movement_engine.queue_list[edge_0_1]) == 1


def test_closed_edge_entry_marks_agent_trapped(movement_engine, network_state):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1])

    movement_engine.add_agent_to_edge(agent, edge_0_1)

    assert agent.status == PacketStatus.TRAPPED
    assert movement_engine.transit_list[edge_0_1] == []

def test_service_rate_limit(movement_engine):
    from flood_evac.models.data import Agent
    
    edge_1_2 = (1, 2, 0)
    # 1->2 has 360 veh/hr = 0.5 veh/tick
    # So one vehicle requires 2 ticks to leave
    
    agent = Agent(agent_id=1, origin_node_id=1, num_vehicles=1, departure_tick=0, route=[1, 2])
    agent.current_node_id = 1
    movement_engine.queue_list[edge_1_2].append(agent)
    
    # Tick 1: adds 0.5 flow credits not enough to move an agent
    movement_engine._process_queues(tick=0)
    assert len(movement_engine.queue_list[edge_1_2]) == 1
    assert movement_engine.flow_credits[edge_1_2] == 0.5

    # Tick 2: adds 0.5 -> 1.0 flow credits, enough to move agent, reaches evacuated
    movement_engine._process_queues(tick=1)
    from flood_evac.models.data import PacketStatus
    assert len(movement_engine.queue_list[edge_1_2]) == 0
    assert movement_engine.flow_credits[edge_1_2] == 0.0
    assert agent.status == PacketStatus.EVACUATED

def test_spillback_blocks_entry(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus
    
    edge_0_1 = (0, 1, 0)
    edge_1_2 = (1, 2, 0)
    
    # Fill edge 1->2 artificially above its storage capacity
    # Put an agent of size 7 in the transit list of 1->2
    blocker = Agent(agent_id=99, origin_node_id=1, num_vehicles=7, departure_tick=0, route=[1, 2])
    blocker.status = PacketStatus.IN_TRANSIT
    movement_engine.transit_list[edge_1_2].append((blocker, 10.0))
    
    # Agent at 0->1 tries to enter 1->2
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    movement_engine.queue_list[edge_0_1].append(agent)
    
    # Give 0->1 plenty of flow credits to move the agent out
    movement_engine.flow_credits[edge_0_1] = 100.0
    
    # Process queues:  should prevent agent from leaving 0->1
    movement_engine._process_queues(tick=0)
    
    assert len(movement_engine.queue_list[edge_0_1]) == 1
    assert movement_engine.queue_list[edge_0_1][0] == agent
    # Agent status remains in queue
    assert getattr(agent, "status", PacketStatus.IN_QUEUE) in [PacketStatus.IN_QUEUE, PacketStatus.IN_TRANSIT]
    # Credits were not spent on a release (agent stayed queued). Banked credits
    # are capped at one tick of service (or the head packet size, whichever is
    # larger) so a cleared spillback cannot dump a whole jam at once: here
    # max(2.5 service rate, 1 head vehicle) == 2.5.
    assert movement_engine.flow_credits[edge_0_1] == 2.5

def test_state_sync(movement_engine, network_state):
    from flood_evac.models.data import Agent

    edge_0_1 = (0, 1, 0)
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=3, departure_tick=0, route=[1, 2])
    movement_engine.queue_list[edge_0_1].append(agent)

    movement_engine._sync_network_state()

    state = network_state.get_edge_state(0, 1, 0)
    assert state.occupancy == 3
    assert state.queue_count == 3


def test_arrival_tick_set_on_evacuated(movement_engine):
    """arrival_tick is recorded when agent transitions to EVACUATED."""
    from flood_evac.models.data import Agent, PacketStatus
    # Agent on edge 1->2 with route [1, 2]. Node 2 is exit.
    agent = Agent(agent_id=10, origin_node_id=1, num_vehicles=1, departure_tick=0, route=[1, 2])
    agent.current_node_id = 1
    edge_1_2 = (1, 2, 0)
    movement_engine.queue_list[edge_1_2].append(agent)
    movement_engine.flow_credits[edge_1_2] = 100.0
    movement_engine._process_queues(tick=5)
    assert agent.status == PacketStatus.EVACUATED
    assert agent.arrival_tick is not None
    assert isinstance(agent.arrival_tick, int)


def test_route_desync_at_node_does_not_evacuate(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    agent = Agent(agent_id=11, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    movement_engine.queue_list[edge_0_1].append(agent)
    movement_engine.flow_credits[edge_0_1] = 100.0

    movement_engine._process_queues(tick=5)

    assert movement_engine.queue_list[edge_0_1] == []
    assert agent.current_node_id == 1
    assert agent.status == PacketStatus.AT_NODE
    assert agent.arrival_tick is None
    assert agent.actual_exit_node_id is None
    assert agent.last_reroute_reason == "route_desync_replan"


def test_route_ending_at_non_exit_does_not_evacuate(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    agent = Agent(agent_id=12, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    movement_engine.queue_list[edge_0_1].append(agent)
    movement_engine.flow_credits[edge_0_1] = 100.0

    movement_engine._process_queues(tick=5)

    assert movement_engine.queue_list[edge_0_1] == []
    assert agent.current_node_id == 1
    assert agent.status == PacketStatus.AT_NODE
    assert agent.arrival_tick is None
    assert agent.actual_exit_node_id is None
    assert agent.last_reroute_reason == "route_ended_before_exit_replan"


def test_configured_exit_set_overrides_graph_exit_metadata(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    movement_engine.exit_node_ids = {99}
    edge_1_2 = (1, 2, 0)
    agent = Agent(agent_id=13, origin_node_id=1, num_vehicles=1, departure_tick=0, route=[1, 2])
    agent.current_node_id = 1
    agent.status = PacketStatus.IN_QUEUE
    movement_engine.queue_list[edge_1_2].append(agent)
    movement_engine.flow_credits[edge_1_2] = 100.0

    movement_engine._process_queues(tick=5)

    assert movement_engine.queue_list[edge_1_2] == []
    assert agent.current_node_id == 2
    assert agent.status == PacketStatus.AT_NODE
    assert agent.arrival_tick is None
    assert agent.actual_exit_node_id is None


def test_trapped_agent_has_no_arrival_tick():
    """TRAPPED agents retain arrival_tick = None (field must exist on Agent)."""
    from flood_evac.models.data import Agent, PacketStatus
    agent = Agent(agent_id=20, origin_node_id=0, num_vehicles=1, departure_tick=0)
    agent.status = PacketStatus.TRAPPED
    assert hasattr(agent, "arrival_tick"), "Agent must have arrival_tick field"
    assert agent.arrival_tick is None


# Parallel-edge handling (audit 1.1): movement must not hardcode key 0

import networkx as nx
from flood_evac.network.state import NetworkState
from flood_evac.config.models import SimulationConfig


def _parallel_engine():
    #node 1->2 has two parallel edges: key 0 and key 1
    g = nx.MultiDiGraph()
    g.add_node(0, is_exit=False)
    g.add_node(1, is_exit=False)
    g.add_node(2, is_exit=True)
    g.add_edge(0, 1, key=0, edge_id=1, length_m=100.0,
               capacity_veh_per_hour=1800.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)
    g.add_edge(1, 2, key=0, edge_id=2, length_m=100.0,
               capacity_veh_per_hour=1800.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)
    g.add_edge(1, 2, key=1, edge_id=3, length_m=100.0,
               capacity_veh_per_hour=1800.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)

    class StubCanonical:
        graph = g
    from flood_evac.engine import MovementEngine
    ns = NetworkState(StubCanonical())
    eng = MovementEngine(ns, SimulationConfig(tick_duration_sec=5.0))
    return eng, ns


def test_best_open_key_skips_closed_parallel():
    #key 0 closed, key 1 open -> helper picks key 1
    eng, ns = _parallel_engine()
    ns.set_speed_multiplier(1, 2, 0, 0.0)  # close key 0
    assert eng._best_open_key(1, 2) == 1


def test_best_open_key_none_when_all_closed():
    eng, ns = _parallel_engine()
    ns.set_speed_multiplier(1, 2, 0, 0.0)
    ns.set_speed_multiplier(1, 2, 1, 0.0)
    assert eng._best_open_key(1, 2) is None


def test_release_uses_open_parallel_key():
    #agent queued on 0->1, next hop 1->2 has key0 closed; must move via key1
    from flood_evac.models.data import Agent, PacketStatus
    eng, ns = _parallel_engine()
    ns.set_speed_multiplier(1, 2, 0, 0.0)  # close key 0 of next hop

    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    eng.queue_list[(0, 1, 0)].append(agent)
    eng.flow_credits[(0, 1, 0)] = 100.0

    eng._process_queues(tick=0)

    # agent left 0->1 and is on the OPEN parallel edge key 1, not trapped/evacuated
    assert agent.status == PacketStatus.IN_TRANSIT
    assert len(eng.transit_list[(1, 2, 1)]) == 1
    assert eng.transit_list[(1, 2, 0)] == []


def test_transit_agent_stranded_when_edge_floods_mid_drive():
    #audit 1.6: edge closes (speed->0) while agent mid-transit -> agent TRAPPED,
    #not coasting to the end
    from flood_evac.models.data import Agent, PacketStatus
    eng, ns = _parallel_engine()
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    eng.add_agent_to_edge(agent, (0, 1, 0))  # 2 ticks of transit
    assert agent.status == PacketStatus.IN_TRANSIT

    # edge floods closed mid-drive
    ns.set_speed_multiplier(0, 1, 0, 0.0)
    eng._advance_transit()

    assert agent.status == PacketStatus.TRAPPED
    assert eng.transit_list[(0, 1, 0)] == []
    assert agent not in [a for a in eng.queue_list[(0, 1, 0)]]


def test_transit_agent_continues_when_edge_open():
    #control: open edge -> agent keeps driving normally (no false stranding)
    from flood_evac.models.data import Agent, PacketStatus
    eng, ns = _parallel_engine()
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    eng.add_agent_to_edge(agent, (0, 1, 0))
    eng._advance_transit()
    assert agent.status == PacketStatus.IN_TRANSIT  # still driving (2-tick edge)


def test_release_trapped_when_all_parallel_closed():
    #both parallel next-hop edges closed -> agent cannot proceed, stays queued
    from flood_evac.models.data import Agent, PacketStatus
    eng, ns = _parallel_engine()
    ns.set_speed_multiplier(1, 2, 0, 0.0)
    ns.set_speed_multiplier(1, 2, 1, 0.0)

    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    eng.queue_list[(0, 1, 0)].append(agent)
    eng.flow_credits[(0, 1, 0)] = 100.0

    eng._process_queues(tick=0)

    # no open next edge: agent must not be falsely evacuated
    assert agent.status != PacketStatus.EVACUATED
    assert eng.transit_list[(1, 2, 0)] == []
    assert eng.transit_list[(1, 2, 1)] == []


# Origin admission gate (audit 1.4): new agents must not pile onto a full
# first edge past jam density; they wait at the origin instead.

def test_try_admit_blocks_when_edge_full(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    # edge 0->1 storage ~13.3 veh (133 * 1 lane * 0.1 km). Fill it.
    blocker = Agent(agent_id=99, origin_node_id=0, num_vehicles=13,
                    departure_tick=0, route=[0, 1])
    blocker.status = PacketStatus.IN_TRANSIT
    movement_engine.transit_list[edge_0_1].append((blocker, 10.0))

    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1])
    admitted = movement_engine.try_admit_to_edge(agent, edge_0_1)

    assert admitted is False
    assert agent.status != PacketStatus.IN_TRANSIT
    # only the blocker is on the edge
    assert len(movement_engine.transit_list[edge_0_1]) == 1


def test_try_admit_succeeds_when_room(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1,
                  departure_tick=0, route=[0, 1])
    admitted = movement_engine.try_admit_to_edge(agent, edge_0_1)

    assert admitted is True
    assert agent.status == PacketStatus.IN_TRANSIT
    assert len(movement_engine.transit_list[edge_0_1]) == 1


def test_storage_helpers(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus

    edge_0_1 = (0, 1, 0)
    assert movement_engine._edge_storage_capacity(edge_0_1) == pytest.approx(13.3)
    assert movement_engine._edge_occupancy(edge_0_1) == 0

    a = Agent(agent_id=5, origin_node_id=0, num_vehicles=3,
              departure_tick=0, route=[0, 1])
    a.status = PacketStatus.IN_TRANSIT
    movement_engine.transit_list[edge_0_1].append((a, 2.0))
    assert movement_engine._edge_occupancy(edge_0_1) == 3
    assert movement_engine.has_storage_room(edge_0_1, 10) is True
    assert movement_engine.has_storage_room(edge_0_1, 11) is False


# Shared intersection capacity (audit 1.3): two approaches into one node
# compete for one conflict point, not each on its own capacity.

def _merge_engine():
    # a(0) -> c(2) and b(1) -> c(2) -> exit(3). Both approaches feed node 2.
    g = nx.MultiDiGraph()
    g.add_node(0, is_exit=False)
    g.add_node(1, is_exit=False)
    g.add_node(2, is_exit=False)
    g.add_node(3, is_exit=True)
    # 720 veh/hr = 1.0 veh per 5s tick. node 2 discharge cap = 1.0/tick.
    g.add_edge(0, 2, key=0, edge_id=1, length_m=100.0,
               capacity_veh_per_hour=720.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)
    g.add_edge(1, 2, key=0, edge_id=2, length_m=100.0,
               capacity_veh_per_hour=720.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)
    # wide outlet with big storage so spillback never blocks
    g.add_edge(2, 3, key=0, edge_id=3, length_m=1000.0,
               capacity_veh_per_hour=9000.0, speed_kph=50.0, ff_time_sec=72.0, lanes_est=4.0)

    class StubCanonical:
        graph = g
    ns = NetworkState(StubCanonical())
    eng = MovementEngineImport()(ns, SimulationConfig(tick_duration_sec=5.0))
    return eng, ns


def MovementEngineImport():
    from flood_evac.engine import MovementEngine
    return MovementEngine


def test_node_discharge_shared_across_approaches():
    from flood_evac.models.data import Agent, PacketStatus
    eng, ns = _merge_engine()

    a = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 2, 3])
    a.current_node_id = 0
    a.status = PacketStatus.IN_QUEUE
    b = Agent(agent_id=2, origin_node_id=1, num_vehicles=1, departure_tick=0, route=[1, 2, 3])
    b.current_node_id = 1
    b.status = PacketStatus.IN_QUEUE
    eng.queue_list[(0, 2, 0)].append(a)
    eng.queue_list[(1, 2, 0)].append(b)
    eng.flow_credits[(0, 2, 0)] = 100.0
    eng.flow_credits[(1, 2, 0)] = 100.0

    eng._process_queues(tick=0)

    # node 2 budget = 1.0/tick: only one approach gets through this tick,
    # the other waits. Without the node cap both would release.
    queued = len(eng.queue_list[(0, 2, 0)]) + len(eng.queue_list[(1, 2, 0)])
    assert queued == 1

    # next tick: fresh node budget releases the other one
    eng._process_queues(tick=1)
    queued = len(eng.queue_list[(0, 2, 0)]) + len(eng.queue_list[(1, 2, 0)])
    assert queued == 0
