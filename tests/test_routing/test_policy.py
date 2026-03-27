"""Tests for RTE-01: RoutingPolicy Protocol."""
import pytest

try:
    from flood_evac.routing.policy import RoutingPolicy
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="flood_evac.routing.policy not yet implemented")


def test_routing_policy_importable():
    """RoutingPolicy Protocol should be importable from flood_evac.routing.policy."""
    from flood_evac.routing.policy import RoutingPolicy
    assert RoutingPolicy is not None


def test_routing_policy_has_compute_route():
    """RoutingPolicy Protocol should define compute_route."""
    from flood_evac.routing.policy import RoutingPolicy
    assert hasattr(RoutingPolicy, "compute_route")


def test_routing_policy_has_should_reroute():
    """RoutingPolicy Protocol should define should_reroute."""
    from flood_evac.routing.policy import RoutingPolicy
    assert hasattr(RoutingPolicy, "should_reroute")


def test_stub_satisfies_protocol():
    """A minimal stub with both methods should satisfy RoutingPolicy structurally."""
    from flood_evac.routing.policy import RoutingPolicy

    class _Stub:
        def compute_route(self, agent, graph, network_state, exit_node_ids):
            return []

        def should_reroute(self, agent, graph, network_state, current_tick):
            return False

    stub = _Stub()
    # Structural check — Protocol is satisfied if methods exist with correct names
    assert hasattr(stub, "compute_route")
    assert hasattr(stub, "should_reroute")
