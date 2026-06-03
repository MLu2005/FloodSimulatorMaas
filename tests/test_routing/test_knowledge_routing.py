#tests for audit 3.1: routers honor per-agent topological knowledge

import types
import pytest
import networkx as nx

try:
    from flood_evac.routing.static import StaticRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="routing not present")

from flood_evac.network.state import NetworkState
from flood_evac.models.data import Agent, PacketStatus


def _canon(g):
    return types.SimpleNamespace(graph=g)


def _knowledge_graph():
    #node 0 to exit 3. short minor path 0->1->3, longer arterial path 0->2->3.
    g = nx.MultiDiGraph()
    for n in range(4):
        g.add_node(n, is_exit=(n == 3))
    # minor short path (total ff 20)
    g.add_edge(0, 1, key=0, edge_id=1, ff_time_sec=10.0, length_m=100.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="residential")
    g.add_edge(1, 3, key=0, edge_id=2, ff_time_sec=10.0, length_m=100.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="residential")
    # arterial longer path (total ff 60)
    g.add_edge(0, 2, key=0, edge_id=3, ff_time_sec=30.0, length_m=300.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="primary")
    g.add_edge(2, 3, key=0, edge_id=4, ff_time_sec=30.0, length_m=300.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="primary")
    return g


def _agent(aid, local_knowledge):
    return Agent(
        agent_id=aid, origin_node_id=0, num_vehicles=1, departure_tick=0,
        local_knowledge=local_knowledge, status=PacketStatus.AT_NODE,
        current_node_id=0,
    )


def test_full_knowledge_takes_short_minor_path():
    #local_knowledge=1.0 -> shortest path via minor roads (back-compat)
    g = _knowledge_graph()
    ns = NetworkState(_canon(g))
    route = StaticRouter().compute_route(_agent(1, 1.0), g, ns, exit_node_ids=[3])
    assert route == [0, 1, 3]


def test_zero_knowledge_herds_onto_arterial():
    #local_knowledge=0.0 -> minor roads unknown, must use longer arterial path
    g = _knowledge_graph()
    ns = NetworkState(_canon(g))
    route = StaticRouter().compute_route(_agent(2, 0.0), g, ns, exit_node_ids=[3])
    assert route == [0, 2, 3]


def test_zero_knowledge_only_minor_path_falls_back():
    #only a minor-road path exists; low-knowledge agent must still get a route
    #(silent ungated fallback), not be falsely trapped
    g = nx.MultiDiGraph()
    for n in range(3):
        g.add_node(n, is_exit=(n == 2))
    g.add_edge(0, 1, key=0, edge_id=1, ff_time_sec=10.0, length_m=100.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="residential")
    g.add_edge(1, 2, key=0, edge_id=2, ff_time_sec=10.0, length_m=100.0,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0,
               highway="residential")
    ns = NetworkState(_canon(g))
    route = StaticRouter().compute_route(_agent(3, 0.0), g, ns, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_congestion_router_zero_knowledge_herds_onto_arterial():
    #congestion router also honors topological knowledge
    from flood_evac.routing.congestion import CongestionAwareRouter
    g = _knowledge_graph()
    ns = NetworkState(_canon(g))
    router = CongestionAwareRouter(congestion_weight=0.5, tick_duration_sec=5.0)
    route = router.compute_route(_agent(2, 0.0), g, ns, exit_node_ids=[3])
    assert route == [0, 2, 3]
