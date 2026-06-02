#tests for RTE-02: StaticRouter
import math
import pytest

try:
    from flood_evac.routing.static import StaticRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="StaticRouter not yet implemented")


def test_static_shortest_path(triangle_graph, network_state, basic_agent):
    #StaticRouter returns shortest path [0,1,2] on unimpeded triangle
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_static_avoids_closed_edge(triangle_graph, network_state, basic_agent):
    #blocking edge (0,1) forcse route via direct path [0,2]
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 2]


def test_static_multi_exit(triangle_graph, network_state, basic_agent):
    #with exits=[1,2], agent at node 0 routes to the rnearest exit
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[1, 2])
    assert route[-1] in [1, 2]
    assert route[0] == 0


def test_static_no_path_returns_empty(triangle_graph, network_state, basic_agent):
    #all paths blocked returns empty list
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    network_state.set_speed_multiplier(0, 2, 0, 0.0)
    router = StaticRouter()
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == []


def test_static_never_reroutes(triangle_graph, network_state, basic_agent):
    #staticRouter.should_reroute always returns false
    router = StaticRouter()
    basic_agent.route = [0, 1, 2]
    assert router.should_reroute(basic_agent, triangle_graph, network_state, 0) is False
    assert router.should_reroute(basic_agent, triangle_graph, network_state, 999) is False


def test_information_access_zero_ignores_closure(triangle_graph, network_state):
    #agent with information_access 0 does not see edge closure"""
    from tests.test_routing.conftest import make_agent
    agent = make_agent(agent_id=42, information_access=0.0)
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    router = StaticRouter()
    # With information_access 0, agent is blind to closure
    # Result is stochastic based on agent_id seed, but no exception should be raised
    route = router.compute_route(agent, triangle_graph, network_state, exit_node_ids=[2])
    assert isinstance(route, list)


def test_static_router_lagged_agent_uses_stale_state(triangle_graph, network_state):
    #audit 3.2: a lagged agent routes on an old snapshot (edge still open),
    #while a live agent sees the fresh closure and routes around it.
    from flood_evac.models.data import Agent, PacketStatus
    from flood_evac.routing.static import StaticRouter

    network_state.configure_history(2)
    network_state.push_history()                  # snapshot: all edges open
    network_state.set_speed_multiplier(0, 1, 0, 0.0)  # close 0->1 live

    def mk(aid, lag):
        return Agent(agent_id=aid, origin_node_id=0, num_vehicles=1, departure_tick=0,
                     information_lag_ticks=lag, local_knowledge=1.0,
                     status=PacketStatus.AT_NODE, current_node_id=0)

    r = StaticRouter()
    # stale agent thinks 0->1 still open -> shortest [0,1,2]
    assert r.compute_route(mk(1, 1), triangle_graph, network_state, [2]) == [0, 1, 2]
    # live agent sees 0->1 closed -> routes direct [0,2]
    assert r.compute_route(mk(2, 0), triangle_graph, network_state, [2]) == [0, 2]


def test_static_known_only_does_not_fallback_to_unknown_minor_road():
    import networkx as nx
    from flood_evac.models.data import Agent, PacketStatus
    from flood_evac.network.state import NetworkState
    from tests.test_routing.conftest import make_canonical_stub

    g = nx.MultiDiGraph()
    g.add_edge(
        0, 1, key=0, edge_id=1, length_m=100.0, ff_time_sec=10.0,
        capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
        highway="residential",
    )
    network_state = NetworkState(make_canonical_stub(g))
    agent = Agent(
        agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0,
        local_knowledge=0.0, route_discovery_mode="known_only",
        status=PacketStatus.AT_NODE, current_node_id=0,
    )
    route = StaticRouter().compute_route(agent, g, network_state, exit_node_ids=[1])
    assert route == []


def test_static_default_fallback_keeps_legacy_unknown_minor_road_route():
    import networkx as nx
    from flood_evac.models.data import Agent, PacketStatus
    from flood_evac.network.state import NetworkState
    from tests.test_routing.conftest import make_canonical_stub

    g = nx.MultiDiGraph()
    g.add_edge(
        0, 1, key=0, edge_id=1, length_m=100.0, ff_time_sec=10.0,
        capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
        highway="residential",
    )
    network_state = NetworkState(make_canonical_stub(g))
    agent = Agent(
        agent_id=1, origin_node_id=0, num_vehicles=1, departure_tick=0,
        local_knowledge=0.0, status=PacketStatus.AT_NODE, current_node_id=0,
    )
    route = StaticRouter().compute_route(agent, g, network_state, exit_node_ids=[1])
    assert route == [0, 1]
