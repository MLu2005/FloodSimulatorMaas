"""Tests for MovementEngine wave 1."""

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
    
    # 0->1 ff_time=10s, tick=5s. Should take 2 ticks exactly.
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

def test_service_rate_limit(movement_engine):
    from flood_evac.models.data import Agent
    
    edge_1_2 = (1, 2, 0)
    # 1->2 has 360 veh/hr = 0.5 veh/tick
    # So 1 vehicle requires 2 ticks (1.0 flow_credit) to leave.
    
    agent = Agent(agent_id=1, origin_node_id=1, num_vehicles=1, departure_tick=0, route=[1, 2])
    agent.current_node_id = 1
    movement_engine.queue_list[edge_1_2].append(agent)
    
    # Tick 1: adds 0.5 flow credits. Not enough to move agent (requires 1).
    movement_engine._process_queues()
    assert len(movement_engine.queue_list[edge_1_2]) == 1
    assert movement_engine.flow_credits[edge_1_2] == 0.5
    
    # Tick 2: adds 0.5 -> 1.0 flow credits. Enough to move! Agent reaches exit (EVACUATED).
    movement_engine._process_queues()
    from flood_evac.models.data import PacketStatus
    assert len(movement_engine.queue_list[edge_1_2]) == 0
    assert movement_engine.flow_credits[edge_1_2] == 0.0
    assert agent.status == PacketStatus.EVACUATED

def test_spillback_blocks_entry(movement_engine):
    from flood_evac.models.data import Agent, PacketStatus
    
    edge_0_1 = (0, 1, 0)
    edge_1_2 = (1, 2, 0)
    
    # Fill edge 1->2 artificially above its storage capacity (capacity = ~6.6)
    # We will put an agent of size 7 in the transit list of 1->2.
    blocker = Agent(agent_id=99, origin_node_id=1, num_vehicles=7, departure_tick=0, route=[1, 2])
    blocker.status = PacketStatus.IN_TRANSIT
    movement_engine.transit_list[edge_1_2].append((blocker, 10.0))
    
    # Agent at 0->1 tries to enter 1->2
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, route=[0, 1, 2])
    agent.current_node_id = 0
    agent.status = PacketStatus.IN_QUEUE
    movement_engine.queue_list[edge_0_1].append(agent)
    
    # Give 0->1 plenty of flow credits to move the agent out.
    movement_engine.flow_credits[edge_0_1] = 100.0
    
    # Process queues: spillback should prevent agent from leaving 0->1
    movement_engine._process_queues()
    
    assert len(movement_engine.queue_list[edge_0_1]) == 1
    assert movement_engine.queue_list[edge_0_1][0] == agent
    # Agent status remains in queue
    assert getattr(agent, "status", PacketStatus.IN_QUEUE) in [PacketStatus.IN_QUEUE, PacketStatus.IN_TRANSIT] 
    # Did not consume flow credits! (100.0 + 2.5 base service rate)
    assert movement_engine.flow_credits[edge_0_1] == 102.5

def test_state_sync(movement_engine, network_state):
    from flood_evac.models.data import Agent
    
    edge_0_1 = (0, 1, 0)
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=3, departure_tick=0, route=[1, 2])
    movement_engine.queue_list[edge_0_1].append(agent)
    
    movement_engine._sync_network_state()
    
    state = network_state.get_edge_state(0, 1, 0)
    assert state.occupancy == 3
    assert state.queue_count == 3
