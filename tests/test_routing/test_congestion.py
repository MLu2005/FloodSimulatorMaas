#Tests for RTE-04: CongestionAwareRouter
import pytest

try:
    from flood_evac.routing.congestion import CongestionAwareRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="CongestionAwareRouter not yet implemented")


def test_congestion_no_congestion_matches_static(triangle_graph, network_state, basic_agent):
    #with congestion_weight=1.0 and zero queues, route matches StaticRouter
    router = CongestionAwareRouter(congestion_weight=1.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_congestion_heavy_queue_shifts_route(triangle_graph, network_state, basic_agent):
    #ith congestion_weight=1.0 and heavy queue on (0,1), route shifts to direct [0,2]
    # Add 1000 vehicles to queue on edge 0->1 (ff_time=10, cap=600 veh/hr)
    network_state.set_queue_count(0, 1, 0, 1000)
    router = CongestionAwareRouter(congestion_weight=1.0, tick_duration_sec=5.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    # Heavy congestion on 0->1 should push agent to direct path [0,2]
    assert route == [0, 2]


def test_congestion_zero_weight_ignores_queues(triangle_graph, network_state, basic_agent):
    #with congestion_weight=0.0, heavy queues are ignored, route remains [0,1,2]
    network_state.set_queue_count(0, 1, 0, 1000)
    router = CongestionAwareRouter(congestion_weight=0.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]


def test_congestion_blocked_edge_infinite_cost(triangle_graph, network_state, basic_agent):
   #blocked edge (speed=0) always has infinite cost regardless of queue
    network_state.set_speed_multiplier(0, 1, 0, 0.0)
    network_state.set_queue_count(0, 1, 0, 0)
    router = CongestionAwareRouter(congestion_weight=1.0)
    route = router.compute_route(basic_agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 2]


def test_congestion_low_info_blind_to_queue(triangle_graph, network_state):
    #information_access=0.0: agent does not perceive queues, ignores heavy
    #queue on 0->1 and keeps the shorter free-flow path [0,1,2] (audit 3.3)
    from flood_evac.models.data import Agent, PacketStatus
    network_state.set_queue_count(0, 1, 0, 1000)
    agent = Agent(agent_id=0, origin_node_id=0, num_vehicles=1, departure_tick=0,
                  information_access=0.0, status=PacketStatus.AT_NODE, current_node_id=0)
    router = CongestionAwareRouter(congestion_weight=1.0, tick_duration_sec=5.0)
    route = router.compute_route(agent, triangle_graph, network_state, exit_node_ids=[2])
    assert route == [0, 1, 2]
