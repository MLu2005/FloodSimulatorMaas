"""Tests for RTE-03: AdaptiveRouter."""
import pytest

try:
    from flood_evac.routing.adaptive import AdaptiveRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="AdaptiveRouter not yet implemented")


def test_adaptive_initial_route(triangle_graph, network_state, basic_agent):
    """AdaptiveRouter.compute_route returns shortest path like StaticRouter."""
    router = AdaptiveRouter(reroute_interval=10)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_adaptive_reroute_on_blocked_edge(triangle_graph, network_state, basic_agent):
    """should_reroute returns True when a route edge is blocked."""
    router = AdaptiveRouter(reroute_interval=100)
    basic_agent.route = [0, 1, 2]
    basic_agent.current_node_id = 0
    # Block edge on the route
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    assert router.should_reroute(basic_agent, triangle_graph, network_state, current_tick=5) is True


def test_adaptive_reroute_on_interval(triangle_graph, network_state, basic_agent):
    """should_reroute returns True at reroute_interval ticks."""
    router = AdaptiveRouter(reroute_interval=10)
    basic_agent.route = [0, 1, 2]
    basic_agent.current_node_id = 0
    assert router.should_reroute(basic_agent, triangle_graph, network_state, current_tick=10) is True


def test_adaptive_no_reroute_between_intervals(triangle_graph, network_state, basic_agent):
    """should_reroute returns False when no blockage and not at interval."""
    router = AdaptiveRouter(reroute_interval=10)
    basic_agent.route = [0, 1, 2]
    basic_agent.current_node_id = 0
    basic_agent.compliance_rate = 1.0
    # Tick 7 is not at interval, no blocked edges
    assert router.should_reroute(basic_agent, triangle_graph, network_state, current_tick=7) is False


def test_adaptive_invalid_interval_raises():
    """AdaptiveRouter with reroute_interval <= 0 raises ValueError."""
    with pytest.raises(ValueError):
        AdaptiveRouter(reroute_interval=0)
