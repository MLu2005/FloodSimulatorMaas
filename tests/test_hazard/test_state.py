"""Unit tests for EdgeState and NetworkState (HAZ-03).

Tests that applying flood events correctly modifies edge state for all
three ImpactType values, and that unknown edges return baseline defaults.
Import guard follows Phase 1 pattern.
"""
import pytest

try:
    from flood_evac.hazard.state import EdgeState, NetworkState
    from flood_evac.config.models import FloodEvent, ImpactType
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="hazard module not yet implemented")


# ---------------------------------------------------------------------------
# EdgeState defaults
# ---------------------------------------------------------------------------

class TestEdgeStateDefaults:
    def test_default_speed_multiplier(self):
        state = EdgeState()
        assert state.speed_multiplier == 1.0

    def test_default_capacity_multiplier(self):
        state = EdgeState()
        assert state.capacity_multiplier == 1.0

    def test_default_is_closed(self):
        state = EdgeState()
        assert state.is_closed is False


# ---------------------------------------------------------------------------
# HAZ-03: NetworkState apply_event() for all impact types
# ---------------------------------------------------------------------------

class TestNetworkStateApplyEvent:
    def test_apply_closed_sets_is_closed(self):
        """CLOSED impact sets is_closed=True; factor is ignored."""
        ns = NetworkState()
        event = FloodEvent(edge_id=10, tick=1, impact=ImpactType.CLOSED, factor=1.0)
        ns.apply_event(event)
        state = ns.get_edge_state(10)
        assert state.is_closed is True

    def test_apply_closed_does_not_change_multipliers(self):
        """CLOSED impact must not modify speed or capacity multipliers."""
        ns = NetworkState()
        event = FloodEvent(edge_id=10, tick=1, impact=ImpactType.CLOSED, factor=0.5)
        ns.apply_event(event)
        state = ns.get_edge_state(10)
        assert state.speed_multiplier == 1.0
        assert state.capacity_multiplier == 1.0

    def test_apply_speed_reduction(self):
        """SPEED_REDUCTION sets speed_multiplier to event.factor."""
        ns = NetworkState()
        event = FloodEvent(edge_id=20, tick=2, impact=ImpactType.SPEED_REDUCTION, factor=0.4)
        ns.apply_event(event)
        state = ns.get_edge_state(20)
        assert state.speed_multiplier == pytest.approx(0.4)
        assert state.capacity_multiplier == 1.0
        assert state.is_closed is False

    def test_apply_capacity_reduction(self):
        """CAPACITY_REDUCTION sets capacity_multiplier to event.factor."""
        ns = NetworkState()
        event = FloodEvent(edge_id=30, tick=3, impact=ImpactType.CAPACITY_REDUCTION, factor=0.7)
        ns.apply_event(event)
        state = ns.get_edge_state(30)
        assert state.capacity_multiplier == pytest.approx(0.7)
        assert state.speed_multiplier == 1.0
        assert state.is_closed is False

    def test_event_is_persistent(self):
        """Flood events persist: state does not reset between queries."""
        ns = NetworkState()
        event = FloodEvent(edge_id=40, tick=1, impact=ImpactType.CLOSED, factor=1.0)
        ns.apply_event(event)
        # Query multiple times — must remain closed
        assert ns.get_edge_state(40).is_closed is True
        assert ns.get_edge_state(40).is_closed is True

    def test_multiple_events_same_edge_last_wins(self):
        """Multiple events on the same edge: the last applied state is current."""
        ns = NetworkState()
        e1 = FloodEvent(edge_id=50, tick=1, impact=ImpactType.SPEED_REDUCTION, factor=0.8)
        e2 = FloodEvent(edge_id=50, tick=2, impact=ImpactType.SPEED_REDUCTION, factor=0.3)
        ns.apply_event(e1)
        ns.apply_event(e2)
        assert ns.get_edge_state(50).speed_multiplier == pytest.approx(0.3)


# ---------------------------------------------------------------------------
# NetworkState.get_edge_state — unknown edges
# ---------------------------------------------------------------------------

class TestNetworkStateGetEdgeState:
    def test_unknown_edge_returns_baseline(self):
        """get_edge_state for an unseen edge returns a fresh baseline EdgeState."""
        ns = NetworkState()
        state = ns.get_edge_state(9999)
        assert state.speed_multiplier == 1.0
        assert state.capacity_multiplier == 1.0
        assert state.is_closed is False

    def test_known_edge_returns_applied_state(self):
        """get_edge_state for a seen edge returns its current modified state."""
        ns = NetworkState()
        event = FloodEvent(edge_id=60, tick=5, impact=ImpactType.CAPACITY_REDUCTION, factor=0.2)
        ns.apply_event(event)
        state = ns.get_edge_state(60)
        assert state.capacity_multiplier == pytest.approx(0.2)
