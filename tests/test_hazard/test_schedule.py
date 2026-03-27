"""Unit tests for FloodScheduleManager (HAZ-01, HAZ-02).

Tests the tick-indexed storage and retrieval of FloodEvent objects.
Import guard follows Phase 1 pattern to keep suite green before implementation.
"""
import pytest

try:
    from flood_evac.hazard.schedule import FloodScheduleManager
    from flood_evac.config.models import FloodEvent, ImpactType
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="hazard module not yet implemented")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def speed_event() -> "FloodEvent":
    return FloodEvent(edge_id=100, tick=3, impact=ImpactType.SPEED_REDUCTION, factor=0.5)


@pytest.fixture
def closed_event() -> "FloodEvent":
    return FloodEvent(edge_id=200, tick=3, impact=ImpactType.CLOSED, factor=1.0)


@pytest.fixture
def capacity_event() -> "FloodEvent":
    return FloodEvent(edge_id=300, tick=7, impact=ImpactType.CAPACITY_REDUCTION, factor=0.3)


# ---------------------------------------------------------------------------
# HAZ-01: Events stored
# ---------------------------------------------------------------------------

class TestFloodScheduleManagerStorage:
    def test_empty_events_list(self):
        """Manager accepts an empty events list without error."""
        mgr = FloodScheduleManager([])
        assert mgr.get_events_at_tick(0) == []

    def test_single_event_stored(self, speed_event):
        """A single event is retrievable by its tick."""
        mgr = FloodScheduleManager([speed_event])
        result = mgr.get_events_at_tick(3)
        assert len(result) == 1
        assert result[0].edge_id == 100

    def test_multiple_events_same_tick(self, speed_event, closed_event):
        """Multiple events at the same tick are all stored and returned."""
        mgr = FloodScheduleManager([speed_event, closed_event])
        result = mgr.get_events_at_tick(3)
        assert len(result) == 2
        edge_ids = {e.edge_id for e in result}
        assert edge_ids == {100, 200}

    def test_events_different_ticks(self, speed_event, capacity_event):
        """Events at different ticks are stored separately and don't bleed."""
        mgr = FloodScheduleManager([speed_event, capacity_event])
        assert len(mgr.get_events_at_tick(3)) == 1
        assert len(mgr.get_events_at_tick(7)) == 1


# ---------------------------------------------------------------------------
# HAZ-02: Query by tick
# ---------------------------------------------------------------------------

class TestFloodScheduleManagerQuery:
    def test_tick_with_no_events_returns_empty_list(self, speed_event):
        """Querying a tick with no events returns an empty list (not KeyError)."""
        mgr = FloodScheduleManager([speed_event])
        assert mgr.get_events_at_tick(999) == []

    def test_tick_zero_is_valid(self):
        """Tick 0 is a valid query target (departure_tick >= 0 from Phase 1)."""
        event = FloodEvent(edge_id=1, tick=0, impact=ImpactType.CLOSED, factor=1.0)
        mgr = FloodScheduleManager([event])
        result = mgr.get_events_at_tick(0)
        assert len(result) == 1
        assert result[0].edge_id == 1

    def test_returned_list_is_independent_copy(self, speed_event):
        """Modifying the returned list does not corrupt internal state."""
        mgr = FloodScheduleManager([speed_event])
        result = mgr.get_events_at_tick(3)
        result.clear()
        assert len(mgr.get_events_at_tick(3)) == 1
