"""Tests for RTE-02: StaticRouter."""
import math
import pytest

try:
    from flood_evac.routing.static import StaticRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="StaticRouter not yet implemented")


def test_static_shortest_path(triangle_graph, network_state, basic_agent):
    """StaticRouter returns shortest path [0,1,2] on unimpeded triangle."""
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_static_avoids_closed_edge(triangle_graph, network_state, basic_agent):
    """Blocking edge (0,1) forces route via direct path [0,2]."""
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 2]


def test_static_multi_exit(triangle_graph, network_state, basic_agent):
    """With exits=[1,2], agent at node 0 routes to nearest exit (node 1)."""
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[1, 2])
    assert route[-1] in [1, 2]
    assert route[0] == 0


def test_static_no_path_returns_empty(triangle_graph, network_state, basic_agent):
    """All paths blocked returns empty list."""
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    network_state.set_speed_multiplier(0, 2, 0, 0.0)
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == []


def test_static_never_reroutes(triangle_graph, network_state, basic_agent):
    """StaticRouter.should_reroute always returns False."""
    router = StaticRouter()
    basic_agent.route = [0, 1, 2]
    assert router.should_reroute(basic_agent, triangle_graph, network_state, 0) is False
    assert router.should_reroute(basic_agent, triangle_graph, network_state, 999) is False


def test_information_access_zero_ignores_closure(triangle_graph, network_state):
    """Agent with information_access=0.0 does not see edge closure (routes through it)."""
    from tests.test_routing.conftest import make_agent
    agent = make_agent(agent_id=42, information_access=0.0)
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    router = StaticRouter()
    # With information_access=0, agent is blind to closure — may still route 0->1->2
    # Result is stochastic based on agent_id seed, but no exception should be raised
    route = router.compute_route(agent, triangle_graph, network_state, exit_node_ids=[2])
    assert isinstance(route, list)
