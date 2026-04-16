"""Phase 15 Wave 0: xfail stubs for TRK-01 (Agent.arrival_tick) and TRK-02 (AgentResult dataclass)."""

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


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_agent_has_arrival_tick_field():
    """TRK-01: Agent dataclass has arrival_tick: int | None = None."""
    from flood_evac.models.data import Agent
    a = Agent(agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0)
    assert hasattr(a, "arrival_tick")
    assert a.arrival_tick is None


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_agent_result_dataclass_has_8_fields():
    """TRK-02: AgentResult has agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks."""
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


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_agent_result_trapped_has_none_arrival():
    """TRK-02: TRAPPED agents have arrival_tick=None, travel_time_sec=None."""
    from flood_evac.models.data import AgentResult, PacketStatus
    ar = AgentResult(
        agent_id=2, origin_node=0, departure_tick=3, arrival_tick=None,
        status=PacketStatus.TRAPPED, route_length_m=0.0,
        travel_time_sec=None, exposure_ticks=5,
    )
    assert ar.arrival_tick is None
    assert ar.travel_time_sec is None
    assert ar.status == PacketStatus.TRAPPED


@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)
def test_simulation_result_has_per_agent_field():
    """TRK-02: SimulationResult has per_agent: list[AgentResult] defaulting to []."""
    from flood_evac.models.data import SimulationResult
    r = SimulationResult()
    assert hasattr(r, "per_agent")
    assert r.per_agent == []
