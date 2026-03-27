"""Tests for RTE-04: CongestionAwareRouter."""
import pytest

try:
    from flood_evac.routing.congestion import CongestionAwareRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="CongestionAwareRouter not yet implemented")


def test_congestion_no_congestion_matches_static(triangle_graph, network_state, basic_agent):
    """With congestion_weight=1.0 and zero queues, route matches StaticRouter."""
    router = CongestionAwareRouter(congestion_weight=1.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_congestion_heavy_queue_shifts_route(triangle_graph, network_state, basic_agent):
    """With congestion_weight=1.0 and heavy queue on (0,1), route shifts to direct [0,2]."""
    # Add 1000 vehicles to queue on edge 0->1 (ff_time=10, cap=600 veh/hr)
    network_state.set_queue_count(0, 1, 0, 1000)
    router = CongestionAwareRouter(congestion_weight=1.0, tick_duration_sec=5.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    # Heavy congestion on 0->1 should push agent to direct path [0,2]
    assert route == [0, 2]


def test_congestion_zero_weight_ignores_queues(triangle_graph, network_state, basic_agent):
    """With congestion_weight=0.0, heavy queues are ignored — route remains [0,1,2]."""
    network_state.set_queue_count(0, 1, 0, 1000)
    router = CongestionAwareRouter(congestion_weight=0.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_congestion_blocked_edge_infinite_cost(triangle_graph, network_state, basic_agent):
    """Blocked edge (speed=0) always has infinite cost regardless of queue."""
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    network_state.set_queue_count(0, 1, 0, 0)
    router = CongestionAwareRouter(congestion_weight=1.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 2]
