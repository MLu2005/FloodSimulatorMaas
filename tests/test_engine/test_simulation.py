"""Tests for SimulationEngine: loop order determinism, trapped detection,
interventions activation, and termination

All tests use lightweight stubs (no real network data) for computation time to be lower
"""
from __future__ import annotations

import math
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import networkx as nx
import pytest

from flood_evac.config.models import (
    BehaviorConfig,
    CapacityAddition,
    DemandConfig,
    DemandEntry,
    HazardConfig,
    InterventionConfig,
    OutputConfig,
    RoutingConfig,
    SimulationConfig,
)
from flood_evac.demand.layer import DemandLayer
from flood_evac.engine.movement import MovementEngine
from flood_evac.engine.simulation import SimulationEngine
from flood_evac.hazard.schedule import FloodScheduleManager
from flood_evac.models.data import Agent, PacketStatus
from flood_evac.network.state import NetworkState



# Helpers

def _make_linear_graph(n_nodes: int = 3) -> nx.MultiDiGraph:
    """Build a linear n-node directed graph: 0 -> 1 -> ... -> n-1

    Node n-1 is the exit. All edges carry the minimal attributes needed by
    NetworkState, MovementEngine, and the routing layer
    """
    g = nx.MultiDiGraph()
    for i in range(n_nodes):
        g.add_node(i, is_exit=(i == n_nodes - 1))
    for i in range(n_nodes - 1):
        g.add_edge(
            i, i + 1,
            key=0,
            edge_id=i + 1,          # edge_id = i+1 (1-indexed)
            length_m=100.0,
            capacity_veh_per_hour=1800.0,
            speed_kph=36.0,
            ff_time_sec=10.0,
            lanes_est=1.0,
        )
    return g


def _make_stub_canonical(g: nx.MultiDiGraph):
    #Wrap a NetworkX graph in a stub that looks like CanonicalNetwork
    return SimpleNamespace(graph=g)


@pytest.fixture
def sim_config():
    return SimulationConfig(tick_duration_sec=5.0, max_ticks=100)


@pytest.fixture
def three_node_setup(sim_config):
    """Return (engine, network_state, demand_layer, movement_engine) for a
    simple 3-node linear graph with one agent starting at node 0
    """
    g = _make_linear_graph(3)
    canonical = _make_stub_canonical(g)
    network_state = NetworkState(canonical)

    demand_config = DemandConfig(
        entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]
    )
    demand_layer = DemandLayer(demand_config, seed=42)

    hazard_schedule = FloodScheduleManager([])  # no flood events
    routing_config = RoutingConfig(strategy="static")

    from flood_evac.routing.factory import build_router
    router = build_router(routing_config, tick_duration_sec=sim_config.tick_duration_sec)

    movement_engine = MovementEngine(network_state, sim_config)

    engine = SimulationEngine(
        config=sim_config,
        network_state=network_state,
        hazard_schedule=hazard_schedule,
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=[2],
    )
    return engine, network_state, demand_layer, movement_engine


def test_simulation_wires_configured_exits_to_movement_engine(three_node_setup):
    engine, _, _, movement_engine = three_node_setup

    assert movement_engine.exit_node_ids == set(engine.exit_node_ids)



# Wave 1: Core 9-Phase Orchestration (SIM-01)


class TestKernelStepOrder:
    #test_kernel_step_order: verify all sub components called in order

    def test_step_increments_tick(self, three_node_setup):
        engine, _, _, _ = three_node_setup
        assert engine.current_tick == -1
        engine.step()
        assert engine.current_tick == 0
        engine.step()
        assert engine.current_tick == 1

    def test_step_calls_phases_in_order(self, sim_config):
        #mock all internal phases and verify they are invoked in sequence
        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        demand_layer = MagicMock()
        demand_layer.tick_depart.return_value = []
        demand_layer.all_agents = []
        demand_layer.agents_by_status.return_value = []

        hazard_schedule = MagicMock()
        hazard_schedule.get_events_at_tick.return_value = []

        router = MagicMock()
        movement_engine = MagicMock()

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
        )

        call_order = []

        original_apply_hazards = engine._apply_hazards
        original_apply_interventions = engine._apply_interventions
        original_update_routing = engine._update_routing
        original_route_activated = engine._route_activated_agents
        original_collect_metrics = engine._collect_metrics
        original_detect_trapped = engine._detect_trapped

        def patch_phase(name, original):
            def wrapper(*args, **kwargs):
                call_order.append(name)
                return original(*args, **kwargs)
            return wrapper

        engine._apply_hazards = patch_phase("hazards", original_apply_hazards)
        engine._apply_interventions = patch_phase("interventions", original_apply_interventions)
        engine._update_routing = patch_phase("routing_update", original_update_routing)
        engine._route_activated_agents = patch_phase("agent_routing", original_route_activated)
        engine._collect_metrics = patch_phase("metrics", original_collect_metrics)
        engine._detect_trapped = patch_phase("trapped", original_detect_trapped)

        engine.step()

        assert call_order == [
            "hazards",
            "interventions",
            "routing_update",
            "agent_routing",
            "metrics",
            "trapped",
        ], f"Phase order mismatch: {call_order}"

        # demand_inject (tick_depart) called between routing_update and agent_routing
        demand_layer.tick_depart.assert_called_once_with(0)
        # movement.step called between agent_routing and metrics
        movement_engine.step.assert_called_once()

    def test_step_returns_tick_snapshot(self, three_node_setup):
        engine, _, _, _ = three_node_setup
        from flood_evac.models.data import TickSnapshot
        snap = engine.step()
        assert isinstance(snap, TickSnapshot)
        assert snap.tick == 0


class TestKernelRunTermination:
    #test_kernel_run_termination: verify loop exits based on max_ticks

    def test_run_terminates_at_max_ticks(self, sim_config):
        #engine stops at max_ticks even if agents are not terminal
        sim_config = SimulationConfig(tick_duration_sec=5.0, max_ticks=5)

        g = _make_linear_graph(2)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        # No agents — is_complete() is always true so we need agents that never clear
        # to test max_ticks boundary properly, use a demand entry with departure_tick=999
        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[1],
        )

        result = engine.run()
        # Should have executed max_ticks=5 ticks (ticks 0..4)
        assert engine.current_tick == 4
        assert len(engine._snapshots) == 5

    def test_run_terminates_when_all_evacuated(self, sim_config):
        #engine stops early when all agents are terminal
        #single agent at the node just before exit, single edge
        g = _make_linear_graph(2)  # node 0 -> node 1 (exit)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[1],
            # max_ticks is 100 by default; agent should evacuate well before that
        )

        result = engine.run()
        # all agents evacuated
        assert result.total_evacuated == 1
        assert result.total_trapped == 0
        # stopped before max_ticks=100
        assert engine.current_tick < 99

    def test_run_returns_simulation_result(self, three_node_setup):
        engine, _, _, _ = three_node_setup
        from flood_evac.models.data import SimulationResult
        result = engine.run()
        assert isinstance(result, SimulationResult)
        assert len(result.snapshots) > 0



# Wave 2: Trapped Detection (SIM-04)

class TestTrappedDetection:
    #test_trapped_detection: hazard blocks path, agent becomes TRAPPED

    def test_agent_trapped_when_only_path_blocked(self, sim_config):
        #inject a flood closure on the only exit edge agent must become TRAPPED
        from flood_evac.config.models import FloodEvent, ImpactType

        # 3-node graph: 0 -> 1 -> 2 (exit). Block edge 1->2 at tick 0
        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        # Block edge_id=2 (the 1->2 edge) at tick 0
        flood_event = FloodEvent(
            edge_id=2, tick=0, impact=ImpactType.CLOSED, factor=0.0
        )
        hazard_schedule = FloodScheduleManager([flood_event])

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
        )

        # run until complete or a few ticks
        for _ in range(10):
            engine.step()
            if engine.is_complete():
                break

        #agent must be TRAPPED
        agents = demand_layer.all_agents
        assert len(agents) == 1
        assert agents[0].status == PacketStatus.TRAPPED

    def test_no_known_route_is_searching_not_physical_trapped(self, sim_config):
        # Local-agent route failure should not be treated as physical trapping
        # while an open full-graph path to the exit still exists.
        g = nx.MultiDiGraph()
        g.add_edge(
            0, 1, key=0, edge_id=1, length_m=100.0,
            capacity_veh_per_hour=1800.0, speed_kph=36.0,
            ff_time_sec=10.0, lanes_est=1.0, highway="residential",
        )
        network_state = NetworkState(_make_stub_canonical(g))
        demand_layer = DemandLayer(
            DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]),
            behavior=BehaviorConfig(
                local_knowledge_baseline=0.0,
                route_discovery_mode="known_only",
            ),
            seed=42,
        )
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[1],
        )

        engine.step()
        agent = demand_layer.all_agents[0]
        assert agent.status == PacketStatus.AT_NODE
        assert agent.route == []
        assert agent.route_failure_count == 1
        assert agent.last_reroute_reason == "searching_for_route"

    def test_delayed_global_discovery_waits_then_routes(self, sim_config):
        # delayed_global agents wait/search first, then use full-graph
        # discovery instead of silently falling back on the first failed route.
        g = nx.MultiDiGraph()
        g.add_edge(
            0, 1, key=0, edge_id=1, length_m=100.0,
            capacity_veh_per_hour=1800.0, speed_kph=36.0,
            ff_time_sec=10.0, lanes_est=1.0, highway="residential",
        )
        network_state = NetworkState(_make_stub_canonical(g))
        demand_layer = DemandLayer(
            DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]),
            behavior=BehaviorConfig(
                local_knowledge_baseline=0.0,
                route_discovery_mode="delayed_global",
                route_discovery_delay_ticks_baseline=2,
            ),
            seed=42,
        )
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[1],
        )

        engine.step()
        agent = demand_layer.all_agents[0]
        assert agent.status == PacketStatus.AT_NODE
        assert agent.route_failure_count == 1

        engine.step()
        assert agent.route == [0, 1]
        assert agent.status in {PacketStatus.IN_TRANSIT, PacketStatus.IN_QUEUE, PacketStatus.EVACUATED}
        assert agent.route_failure_count == 2
        assert agent.route_search_ticks == 0

    def test_agent_not_trapped_when_alternative_path_exists(self, sim_config):
        #agent is NOT trapped if an alternative path to exit is open
        from flood_evac.config.models import FloodEvent, ImpactType

        # 4-node graph: 0->1->3 (direct), also 0->2->3 (alternative), exit
        g = nx.MultiDiGraph()
        g.add_node(0, is_exit=False)
        g.add_node(1, is_exit=False)
        g.add_node(2, is_exit=False)
        g.add_node(3, is_exit=True)

        g.add_edge(0, 1, key=0, edge_id=1, length_m=100.0,
                   capacity_veh_per_hour=1800.0, ff_time_sec=10.0, lanes_est=1.0)
        g.add_edge(1, 3, key=0, edge_id=2, length_m=100.0,
                   capacity_veh_per_hour=1800.0, ff_time_sec=10.0, lanes_est=1.0)
        g.add_edge(0, 2, key=0, edge_id=3, length_m=200.0,
                   capacity_veh_per_hour=1800.0, ff_time_sec=20.0, lanes_est=1.0)
        g.add_edge(2, 3, key=0, edge_id=4, length_m=200.0,
                   capacity_veh_per_hour=1800.0, ff_time_sec=20.0, lanes_est=1.0)

        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        # Block the direct path (edge 1->3, edge_id=2) at tick 0
        flood_event = FloodEvent(
            edge_id=2, tick=0, impact=ImpactType.CLOSED, factor=0.0
        )
        hazard_schedule = FloodScheduleManager([flood_event])

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="adaptive", reroute_interval=1), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[3],
        )

        for _ in range(50):
            engine.step()
            if engine.is_complete():
                break

        agents = demand_layer.all_agents
        assert agents[0].status == PacketStatus.EVACUATED, (
            f"Expected EVACUATED, got {agents[0].status}"
        )



# Wave 3: Interventions Activation (INT-01, INT-02)

class TestInterventionCapacityBoost:
    #test_intervention_capacity_boost: capacity multiplier updates at exact tick

    def test_capacity_boost_applied_at_intervention_tick(self, sim_config):
       #nterventionConfig capacity_addition applies at the scheduled tick
        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        # Edge 0->1 has edge_id=1, boost at tick 2
        intervention = InterventionConfig(
            capacity_additions=[CapacityAddition(edge_id=1, capacity_factor=2.0)]
        )
        intervention_schedule = {2: intervention}

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
            intervention_schedule=intervention_schedule,
        )

        # Before intervention: capacity_multiplier == 1.0
        edge_key = network_state._edge_id_to_key[1]
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(1.0)

        # Run tick 0 and tick 1 no change yet
        engine.step()  # tick 0
        engine.step()  # tick 1
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(1.0)

        # Run tick 2 — intervention applies
        engine.step()  # tick 2
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(2.0)

    def test_capacity_boost_not_applied_before_tick(self, sim_config):
        #capacity multiplier remains 1.0 before the intervention tick
        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        intervention = InterventionConfig(
            capacity_additions=[CapacityAddition(edge_id=1, capacity_factor=3.0)]
        )
        intervention_schedule = {5: intervention}

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
            intervention_schedule=intervention_schedule,
        )

        edge_key = network_state._edge_id_to_key[1]
        for _ in range(4):  # ticks 0-3
            engine.step()
        # Still 1.0, intervention at tick 5 not yet reached
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(1.0)


class TestInterventionContraflow:
    #test_intervention_contraflow: contraflow keeps forward direction open and boosts it

    def test_contraflow_boosts_forward_direction_at_tick(self, sim_config):
        #contraflow intervention boosts the forward edge at the designated tick (no opposing edge here)
        from flood_evac.config.models import FloodEvent, ImpactType

        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        # Apply contraflow on edge_id=1 (0->1) at tick 3
        intervention = InterventionConfig(
            contraflow_edges=[1]  # edge 0->1
        )
        intervention_schedule = {3: intervention}

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
            intervention_schedule=intervention_schedule,
        )

        edge_key = network_state._edge_id_to_key[1]

        # Before tick 3: edge is open, not yet boosted
        for _ in range(3):  # ticks 0, 1, 2
            engine.step()
        assert network_state._states[edge_key].speed_multiplier == pytest.approx(1.0)
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(1.0)

        # Tick 3: contraflow fires
        engine.step()
        # Forward direction stays open and gets boosted
        assert network_state._states[edge_key].speed_multiplier == pytest.approx(1.0)
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(2.0)
        assert network_state._states[edge_key].storage_multiplier == pytest.approx(2.0)
        # Edge should be in contraflow tracking set
        assert 1 in network_state._contraflow_edges

    def test_contraflow_boosts_at_tick_0(self, sim_config):
        #contraflow applied at tick 0 boosts forward edge immediately
        g = _make_linear_graph(3)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        intervention = InterventionConfig(contraflow_edges=[1])
        intervention_schedule = {0: intervention}

        demand_config = DemandConfig(
            entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]
        )
        demand_layer = DemandLayer(demand_config, seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
            intervention_schedule=intervention_schedule,
        )

        engine.step()  # tick 0
        edge_key = network_state._edge_id_to_key[1]
        assert network_state._states[edge_key].speed_multiplier == pytest.approx(1.0)
        assert network_state._states[edge_key].capacity_multiplier == pytest.approx(2.0)
        assert 1 in network_state._contraflow_edges


class TestRerouteTransitSync:
    #reroute of an in-transit agent must keep the node it drives toward,
    #so it is not falsely evacuated mid-network (audit 2.1)

    def _branch_graph(self):
        # path via node 1 (0->1->3) plus a cheaper path that skips node 1 (0->2->3)
        g = nx.MultiDiGraph()
        for n in range(4):
            g.add_node(n, is_exit=(n == 3))

        def _add(u, v, eid, ff):
            g.add_edge(
                u, v, key=0, edge_id=eid, length_m=100.0,
                capacity_veh_per_hour=1800.0, speed_kph=36.0,
                ff_time_sec=ff, lanes_est=1.0,
            )

        _add(0, 1, 1, 10.0)
        _add(1, 3, 2, 10.0)
        _add(0, 2, 3, 1.0)
        _add(2, 3, 4, 1.0)
        return g

    def _make_engine(self, g, sim_config, agents):
        from flood_evac.routing.factory import build_router
        network_state = NetworkState(_make_stub_canonical(g))
        demand_layer = DemandLayer(DemandConfig(entries=[]), seed=42)
        demand_layer._agents = agents
        hazard_schedule = FloodScheduleManager([])
        router = build_router(
            RoutingConfig(strategy="adaptive", reroute_interval=1),
            tick_duration_sec=sim_config.tick_duration_sec,
        )
        movement_engine = MovementEngine(network_state, sim_config)
        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[3],
        )
        return engine, network_state, movement_engine

    def test_reroute_keeps_heading_node(self, sim_config):
        #shortest path from edge start skips node 1, reroute must still keep node 1
        g = self._branch_graph()
        agent = Agent(
            agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0,
            route=[0, 1, 3], current_node_id=0, status=PacketStatus.IN_TRANSIT,
        )
        engine, _, _ = self._make_engine(g, sim_config, [agent])
        engine._update_routing(0)
        # node 1 is the node the agent drives toward, it must stay in the route
        assert 1 in agent.route

    def test_in_transit_agent_not_falsely_evacuated(self, sim_config):
        #after reroute mid-transit, arriving at non-exit node 1 must not evacuate
        g = self._branch_graph()
        agent = Agent(
            agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0,
            route=[0, 1, 3], current_node_id=0, status=PacketStatus.IN_TRANSIT,
        )
        engine, _, movement_engine = self._make_engine(g, sim_config, [agent])
        # agent in transit on edge 0->1, one tick from arrival
        movement_engine.transit_list[(0, 1, 0)].append((agent, 1.0))
        movement_engine._active_transit_edges.add((0, 1, 0))
        engine._update_routing(0)
        movement_engine.step(1)
        # node 1 is not an exit, agent must keep going, not evacuate
        assert agent.status != PacketStatus.EVACUATED
        assert agent.current_node_id == 1


class TestFloodDepthHazard:
    #FLOOD events set edge depth in NetworkState and derive speed (audit 4.1)

    def test_flood_event_sets_depth_and_closes_deep(self, sim_config):
        from flood_evac.config.models import FloodEvent, ImpactType

        g = _make_linear_graph(3)
        network_state = NetworkState(_make_stub_canonical(g))
        # deep flood on edge_id=2 (1->2) at tick 0
        ev = FloodEvent(edge_id=2, tick=0, impact=ImpactType.FLOOD, factor=0.0, depth_m=0.6)
        hazard_schedule = FloodScheduleManager([ev])
        demand_layer = DemandLayer(DemandConfig(entries=[]), seed=42)
        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)
        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
        )
        engine.step()  # tick 0
        edge_key = network_state._edge_id_to_key[2]
        state = network_state._states[edge_key]
        assert state.flood_depth_m == pytest.approx(0.6)
        assert state.speed_multiplier == pytest.approx(0.0)

    def test_shallow_flood_event_keeps_edge_open(self, sim_config):
        from flood_evac.config.models import FloodEvent, ImpactType

        g = _make_linear_graph(3)
        network_state = NetworkState(_make_stub_canonical(g))
        ev = FloodEvent(edge_id=2, tick=0, impact=ImpactType.FLOOD, factor=0.0, depth_m=0.1)
        hazard_schedule = FloodScheduleManager([ev])
        demand_layer = DemandLayer(DemandConfig(entries=[]), seed=42)
        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)
        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[2],
        )
        engine.step()  # tick 0
        edge_key = network_state._edge_id_to_key[2]
        state = network_state._states[edge_key]
        assert state.flood_depth_m == pytest.approx(0.1)
        assert 0.0 < state.speed_multiplier < 1.0


# Additional integration tests

class TestEngineIntegration:
    #End-to-end integration smoke tests

    def test_no_agents_is_immediately_complete(self, sim_config):
        #Engine with no demand agents is complete before any step
        g = _make_linear_graph(2)
        canonical = _make_stub_canonical(g)
        network_state = NetworkState(canonical)

        demand_layer = DemandLayer(DemandConfig(entries=[]), seed=42)
        hazard_schedule = FloodScheduleManager([])

        from flood_evac.routing.factory import build_router
        router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
        movement_engine = MovementEngine(network_state, sim_config)

        engine = SimulationEngine(
            config=sim_config,
            network_state=network_state,
            hazard_schedule=hazard_schedule,
            demand_layer=demand_layer,
            router=router,
            movement_engine=movement_engine,
            exit_node_ids=[1],
        )

        assert engine.is_complete() is True
        result = engine.run()
        assert result.total_evacuated == 0
        assert result.total_trapped == 0

    def test_snapshot_counts_sum_to_total_agents(self, three_node_setup):
        #Each tick snapshot field sum equals total agent count
        engine, _, demand_layer, _ = three_node_setup
        total_agents = len(demand_layer.all_agents)

        for _ in range(10):
            snap = engine.step()
            snap_total = (
                snap.waiting
                + snap.at_node
                + snap.in_transit
                + snap.in_queue
                + snap.evacuated
                + snap.trapped
            )
            assert snap_total == total_agents, (
                f"Tick {snap.tick}: snapshot sum {snap_total} != total {total_agents}"
            )
            if engine.is_complete():
                break


def test_update_routing_respects_willingness():
    from unittest.mock import MagicMock
    from flood_evac.models.data import Agent, PacketStatus
    from flood_evac.engine.simulation import SimulationEngine
    
    # Agent always asks for reroute, but willingness is 0
    agent = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, rerouting_willingness=0.0)
    agent.status = PacketStatus.IN_TRANSIT
    
    demand = MagicMock()
    demand.agents_by_status.return_value = [agent]
    
    router = MagicMock()
    router.should_reroute.return_value = True
    
    ns = MagicMock()
    engine = SimulationEngine(
        config=MagicMock(),
        network_state=ns,
        hazard_schedule=MagicMock(),
        demand_layer=demand,
        router=router,
        movement_engine=MagicMock(),
        exit_node_ids=[1]
    )
    engine._update_routing(tick=0)
    
    # compute_route should NOT be called because willingness is 0
    router.compute_route.assert_not_called()


def test_godot_frames_can_be_disabled(sim_config):
    g = _make_linear_graph(2)
    canonical = _make_stub_canonical(g)
    network_state = NetworkState(canonical)
    demand_layer = DemandLayer(
        DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)]),
        seed=42,
    )
    hazard_schedule = FloodScheduleManager([])

    from flood_evac.routing.factory import build_router
    router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
    movement_engine = MovementEngine(network_state, sim_config)

    engine = SimulationEngine(
        config=sim_config,
        network_state=network_state,
        hazard_schedule=hazard_schedule,
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=[1],
        output_config=OutputConfig(write_godot=False),
    )

    engine.step()

    assert engine.godot_frames == []


def test_godot_frame_interval_downsamples_frames(sim_config):
    g = _make_linear_graph(2)
    canonical = _make_stub_canonical(g)
    network_state = NetworkState(canonical)
    demand_layer = DemandLayer(
        DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=999)]),
        seed=42,
    )
    hazard_schedule = FloodScheduleManager([])

    from flood_evac.routing.factory import build_router
    router = build_router(RoutingConfig(strategy="static"), tick_duration_sec=5.0)
    movement_engine = MovementEngine(network_state, sim_config)

    engine = SimulationEngine(
        config=sim_config,
        network_state=network_state,
        hazard_schedule=hazard_schedule,
        demand_layer=demand_layer,
        router=router,
        movement_engine=movement_engine,
        exit_node_ids=[1],
        output_config=OutputConfig(write_godot=True, godot_frame_interval=2),
    )

    engine.step()
    engine.step()
    engine.step()

    assert [frame["tick"] for frame in engine.godot_frames] == [0, 2]
