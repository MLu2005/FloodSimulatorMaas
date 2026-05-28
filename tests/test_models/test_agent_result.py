"""Tests for Agent.arrival_tick tracking and the AgentResult dataclass."""

import pytest

try:
    from flood_evac.models.data import Agent, PacketStatus, SimulationResult
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.models.data not yet implemented",
)


def test_agent_has_arrival_tick_field():
    """Agent dataclass has arrival_tick: int | None = None."""
    from flood_evac.models.data import Agent
    a = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0)
    assert hasattr(a, "arrival_tick")
    assert a.arrival_tick is None


def test_agent_result_dataclass_has_outcome_fields():
    """AgentResult keeps the original per-agent movement outcome fields."""
    from flood_evac.models.data import AgentResult, PacketStatus
    ar = AgentResult(
        agent_id=1, origin_node=0, departure_tick=5, arrival_tick=10,
        status=PacketStatus.EVACUATED, route_length_m=500.0,
        travel_time_sec=25.0, exposure_ticks=0,
    )
    assert ar.agent_id == 1
    assert ar.origin_node == 0
    assert ar.departure_tick == 5
    assert ar.arrival_tick == 10
    assert ar.status == PacketStatus.EVACUATED
    assert ar.route_length_m == 500.0
    assert ar.travel_time_sec == 25.0
    assert ar.exposure_ticks == 0
    assert ar.num_vehicles == 1
    assert ar.effective_departure_tick == 5


def test_agent_result_can_store_behavior_fields():
    """AgentResult persists behavior traits for validation analysis."""
    from flood_evac.models.data import AgentResult, PacketStatus
    ar = AgentResult(
        agent_id=3, origin_node=10, departure_tick=5, arrival_tick=15,
        status=PacketStatus.EVACUATED, route_length_m=700.0,
        travel_time_sec=50.0, exposure_ticks=1,
        num_vehicles=4, departure_delay=3, compliance_rate=0.76,
        information_access=0.9, rerouting_willingness=0.75,
        vehicle_type="bus", risk_tolerance=0.25,
        max_flood_depth_crossable=0.4, evacuation_order_adherence=0.8,
        local_knowledge=0.5, panic_level=0.35, household_size=3,
    )
    assert ar.num_vehicles == 4
    assert ar.effective_departure_tick == 8
    assert ar.compliance_rate == 0.76
    assert ar.vehicle_type == "bus"
    assert ar.household_size == 3


def test_agent_result_trapped_has_none_arrival():
    """TRAPPED agents have arrival_tick=None and travel_time_sec=None."""
    from flood_evac.models.data import AgentResult, PacketStatus
    ar = AgentResult(
        agent_id=2, origin_node=0, departure_tick=3, arrival_tick=None,
        status=PacketStatus.TRAPPED, route_length_m=0.0,
        travel_time_sec=None, exposure_ticks=5,
    )
    assert ar.arrival_tick is None
    assert ar.travel_time_sec is None
    assert ar.status == PacketStatus.TRAPPED


def test_simulation_result_has_per_agent_field():
    """SimulationResult has per_agent: list[AgentResult] defaulting to []."""
    from flood_evac.models.data import SimulationResult
    r = SimulationResult()
    assert hasattr(r, "per_agent")
    assert r.per_agent == []
