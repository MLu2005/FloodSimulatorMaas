"""Test fixtures for MovementEngine."""
import pytest
import networkx as nx
from flood_evac.network.loader import CanonicalNetwork
from flood_evac.network.state import NetworkState
from flood_evac.config.models import SimulationConfig
from flood_evac.models.data import Agent, PacketStatus


@pytest.fixture
def test_config():
    """Returns a test config with 5.0 tick duration."""
    return SimulationConfig(tick_duration_sec=5.0)


@pytest.fixture
def make_3node_graph():
    """Factory for a 3-node graph with specific capacity constraints.
    
    Node 0 -> 1 -> 2.
    Edge 0->1: high capacity (1800 veh/hr = 0.5 veh/sec), speed 36 km/h. Length 100m.
       Service rate per 5s tick: 2.5 veh/tick
       Storage: ~13 vehicles (133 * 1 * 0.1)
    Edge 1->2: bottleneck (360 veh/hr = 0.1 veh/sec), speed 18 km/h. Length 50m.
       Service rate per 5s tick: 0.5 veh/tick
       Storage: ~6 vehicles (133 * 1 * 0.05)
    """
    def _make():
        g = nx.MultiDiGraph()
        g.add_node(0, is_exit=False)
        g.add_node(1, is_exit=False)
        g.add_node(2, is_exit=True)

        # ff_time = length_m / (speed_kph / 3.6)
        # 100 / (36 / 3.6) = 100 / 10 = 10s
        g.add_edge(0, 1, key=0, edge_id=1, length_m=100.0,
                   capacity_veh_per_hour=1800.0, speed_kph=36.0, ff_time_sec=10.0, lanes_est=1.0)
        
        # 50 / (18 / 3.6) = 50 / 5 = 10s
        g.add_edge(1, 2, key=0, edge_id=2, length_m=50.0,
                   capacity_veh_per_hour=360.0, speed_kph=18.0, ff_time_sec=10.0, lanes_est=1.0)

        class StubCanonical:
            graph = g
        return StubCanonical()
    return _make


@pytest.fixture
def canonical_3node(make_3node_graph):
    return make_3node_graph()


@pytest.fixture
def network_state(canonical_3node):
    return NetworkState(canonical_3node)


@pytest.fixture
def movement_engine(network_state, test_config):
    # Dynamic import to avoid early errors if not yet implemented
    from flood_evac.engine import MovementEngine
    return MovementEngine(network_state, test_config)
