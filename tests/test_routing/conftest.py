"""Shared fixtures for routing layer tests.

Uses the established 3-node triangle pattern from test_network/test_state.py.
Triangle topology:
    0 --(ff=10, cap=600)--> 1 --(ff=20, cap=600)--> 2 (exit)
    0 --(ff=50, cap=600)-------------------------> 2 (exit)
Shortest: 0->1->2 (cost 30). Direct: 0->2 (cost 50).
"""
import types
import networkx as nx
import pytest

from flood_evac.network.state import NetworkState
from flood_evac.models.data import Agent, PacketStatus


def make_triangle_graph() -> nx.MultiDiGraph:
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=100,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0)
    G.add_edge(1, 2, key=0, ff_time_sec=20.0, edge_id=101,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0)
    G.add_edge(0, 2, key=0, ff_time_sec=50.0, edge_id=102,
               capacity_veh_per_hour=600.0, speed_kph=36.0, lanes_est=1.0)
    return G


def make_canonical_stub(graph: nx.MultiDiGraph):
    return types.SimpleNamespace(graph=graph)


def make_agent(agent_id: int = 0, origin: int = 0,
               compliance_rate: float = 1.0,
               information_access: float = 1.0,
               rerouting_willingness: float = 1.0) -> Agent:
    a = Agent(
        agent_id=agent_id,
        origin_node_id=origin,
        num_vehicles=1,
        departure_tick=0,
        compliance_rate=compliance_rate,
        information_access=information_access,
        rerouting_willingness=rerouting_willingness,
        status=PacketStatus.AT_NODE,
        current_node_id=origin,
    )
    return a


@pytest.fixture
def triangle_graph():
    return make_triangle_graph()


@pytest.fixture
def network_state(triangle_graph):
    return NetworkState(make_canonical_stub(triangle_graph))


@pytest.fixture
def basic_agent():
    return make_agent()


EXIT_NODES = [2]
