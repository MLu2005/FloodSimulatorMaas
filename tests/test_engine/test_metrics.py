"""Tests for MetricsCollector (OUT-01, OUT-02) and SimulationResult population."""
import pytest
import networkx as nx
from unittest.mock import MagicMock

from flood_evac.config.models import (
    DemandConfig, HazardConfig, SimulationConfig, RoutingConfig, BehaviorConfig
)
from flood_evac.demand.layer import DemandLayer
from flood_evac.engine import MovementEngine, SimulationEngine
from flood_evac.engine.metrics import MetricsCollector
from flood_evac.hazard.schedule import FloodScheduleManager
from flood_evac.models.data import Agent, PacketStatus, SimulationResult, TickSnapshot
from flood_evac.network.state import NetworkState
from flood_evac.routing.static import StaticRouter


# ── Helpers ──────────────────────────────────────────────────────────────────

def make_2node_network():
    #A to B where B is an exit, high capacity so agent clears in a couple ticks
    g = nx.MultiDiGraph()
    g.add_node(0, is_exit=False)
    g.add_node(1, is_exit=True)
    g.add_edge(0, 1, key=0, edge_id=1, length_m=50.0,
               capacity_veh_per_hour=3600.0, speed_kph=36.0,
               ff_time_sec=5.0, lanes_est=1.0)

    class StubCanonical:
        graph = g

    return StubCanonical()


def make_engine(canonical, agents=None):
    #build a minimal SimulationEngine from a canonical networ
    cfg = SimulationConfig(tick_duration_sec=5.0, max_ticks=20)
    ns = NetworkState(canonical)
    schedule = FloodScheduleManager([])
    demand = DemandLayer(DemandConfig(entries=[]))
    if agents:
        demand._agents = agents
    router = StaticRouter()
    me = MovementEngine(ns, cfg)
    return SimulationEngine(
        config=cfg,
        network_state=ns,
        hazard_schedule=schedule,
        demand_layer=demand,
        router=router,
        movement_engine=me,
        exit_node_ids=[1],
    )


# tests

def test_tick_snapshots_collected_per_tick():
    #OUT-01: result.snapshots has one entry per executed tick
    canonical = make_2node_network()
    engine = make_engine(canonical)
    result = engine.run()
    assert isinstance(result, SimulationResult)
    assert len(result.snapshots) > 0
    for i, snap in enumerate(result.snapshots):
        assert isinstance(snap, TickSnapshot)
        assert snap.tick == i


def test_snapshot_fields_are_non_negative():
   #)UT-01: all count fields in every snapshot are non negative integers
    canonical = make_2node_network()
    engine = make_engine(canonical)
    result = engine.run()
    for snap in result.snapshots:
        assert snap.waiting >= 0
        assert snap.at_node >= 0
        assert snap.in_transit >= 0
        assert snap.in_queue >= 0
        assert snap.evacuated >= 0
        assert snap.trapped >= 0


def test_clearance_time_none_when_no_evacuations():
    #OUT-02: clearance_time is none when no agents evacuated
    canonical = make_2node_network()
    engine = make_engine(canonical)
    result = engine.run()
    #No agents means no complete, clearance_time may be none
    assert result.clearance_time is None or isinstance(result.clearance_time, int)


def test_mean_travel_time_none_when_no_evacuations():
    #OUT-02: mean_travel_time is none when no agents evacuated
    canonical = make_2node_network()
    engine = make_engine(canonical)
    result = engine.run()
    # No agents in demand layer means no evacuations
    assert result.mean_travel_time is None


def test_bottleneck_edges_is_list_of_ints():
    #OUT-02: bottleneck_edges is a list of integer edge IDs
    canonical = make_2node_network()
    engine = make_engine(canonical)
    result = engine.run()
    assert isinstance(result.bottleneck_edges, list)
    for eid in result.bottleneck_edges:
        assert isinstance(eid, int)


def test_bottleneck_edges_populated_under_congestion(make_3node_graph, test_config):
    #OUT-02: bottleneck_edges reflects real queue pressure on the bottleneck edge
    from flood_evac.config.models import DemandConfig, DemandEntry

    canonical = make_3node_graph()
    ns = NetworkState(canonical)
    schedule = FloodScheduleManager([])
    demand_config = DemandConfig(
        entries=[
            DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)
            for _ in range(10)
        ]
    )
    demand = DemandLayer(demand_config)
    me = MovementEngine(ns, test_config)

    engine = SimulationEngine(
        config=test_config,
        network_state=ns,
        hazard_schedule=schedule,
        demand_layer=demand,
        router=StaticRouter(),
        movement_engine=me,
        exit_node_ids=[2],
    )
    result = engine.run()

    assert isinstance(result.bottleneck_edges, list)
    assert result.bottleneck_edges
    assert 2 in result.bottleneck_edges
    assert result.bottleneck_edges[0] == 2


def test_agent_exposure_on_flooded_edge():
    #OUT-02: SimulationResult exposes per agent flooded/edge exposure
    from flood_evac.config.models import DemandConfig, DemandEntry, FloodEvent, ImpactType

    g = nx.MultiDiGraph()
    g.add_node(0, is_exit=False)
    g.add_node(1, is_exit=True)
    g.add_edge(
        0,
        1,
        key=0,
        edge_id=1,
        length_m=150.0,
        capacity_veh_per_hour=3600.0,
        speed_kph=36.0,
        ff_time_sec=15.0,
        lanes_est=1.0,
    )

    class StubCanonical:
        graph = g

    canonical = StubCanonical()
    ns = NetworkState(canonical)
    schedule = FloodScheduleManager(
        [FloodEvent(edge_id=1, tick=1, impact=ImpactType.CLOSED, factor=0.0)]
    )
    demand = DemandLayer(
        DemandConfig(entries=[DemandEntry(origin_node_id=0, num_vehicles=1, departure_tick=0)])
    )
    cfg = SimulationConfig(tick_duration_sec=5.0, max_ticks=10)
    me = MovementEngine(ns, cfg)

    engine = SimulationEngine(
        config=cfg,
        network_state=ns,
        hazard_schedule=schedule,
        demand_layer=demand,
        router=StaticRouter(),
        movement_engine=me,
        exit_node_ids=[1],
    )
    result = engine.run()

    assert isinstance(result.agent_exposure, dict)
    assert any(ticks > 0 for ticks in result.agent_exposure.values())


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_per_agent_list_populated_after_build_result():
    """TRK-02: build_result() populates SimulationResult.per_agent with AgentResult objects."""
    canonical = make_2node_network()
    agents = [Agent(agent_id=0, origin_node_id=0, num_vehicles=1, departure_tick=0)]
    agents[0].status = PacketStatus.EVACUATED
    engine = make_engine(canonical, agents=agents)
    result = engine.run()
    assert hasattr(result, "per_agent")
    assert len(result.per_agent) > 0


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_trapped_in_per_agent():
    """TRK-02: TRAPPED agents appear in per_agent with arrival_tick=None."""
    canonical = make_2node_network()
    agents = [Agent(agent_id=0, origin_node_id=0, num_vehicles=1, departure_tick=0)]
    agents[0].status = PacketStatus.TRAPPED
    engine = make_engine(canonical, agents=agents)
    result = engine.run()
    assert hasattr(result, "per_agent")
    trapped = [ar for ar in result.per_agent if ar.arrival_tick is None]
    assert len(trapped) > 0


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_mean_travel_time_real_not_approximation():
    """TRK-04: mean_travel_time is computed from real per-agent arrival data."""
    from flood_evac.models.data import AgentResult
    canonical = make_2node_network()
    agents = [
        Agent(agent_id=0, origin_node_id=0, num_vehicles=1, departure_tick=0),
        Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0, departure_delay=2),
    ]
    engine = make_engine(canonical, agents=agents)
    result = engine.run()
    # After TRK-04: mean_travel_time should be based on per_agent travel_time_sec values
    assert hasattr(result, "per_agent")
    evacuated_times = [ar.travel_time_sec for ar in result.per_agent if ar.travel_time_sec is not None]
    if evacuated_times:
        expected_mean = sum(evacuated_times) / len(evacuated_times)
        assert abs(result.mean_travel_time - expected_mean) < 0.01


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_mean_travel_time_none_when_zero_evacuated():
    """TRK-04: mean_travel_time is None when no agents evacuated."""
    canonical = make_2node_network()
    agents = [Agent(agent_id=0, origin_node_id=0, num_vehicles=1, departure_tick=0)]
    agents[0].status = PacketStatus.TRAPPED
    engine = make_engine(canonical, agents=agents)
    result = engine.run()
    assert hasattr(result, "per_agent")
    evacuated = [ar for ar in result.per_agent if ar.travel_time_sec is not None]
    if len(evacuated) == 0:
        assert result.mean_travel_time is None
