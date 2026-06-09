# Co-authored-by: lars <lars.van.dijnen@gmail.com>
"""
Tests for NET-04: Mutable per-edge runtime state overlay

Covers EdgeState dataclass defaults and mutation, NetworkState initialization
coverage , accessor methods, and edge_id reverse
lookup 

All tests use a synthetic 3-node/3-edge MultiDiGraph stand in so this file
has no dependency on Phase 2's CanonicalNetwork class
"""
import types

import networkx as nx
import pytest

try:
    from flood_evac.network.state import EdgeState, NetworkState
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.network.state not yet implemented",
)


# Helpers

def _make_synthetic_graph() -> nx.MultiDiGraph:
    """Return a minimal 3-node/3-edge MultiDiGraph for testing

    Triangle topology:
        0 -> 1 (ff_time_sec=10, edge_id=100)
        1 -> 2 (ff_time_sec=20, edge_id=101)
        0 -> 2 (ff_time_sec=50, edge_id=102)

    Shortest path from 0 to 2 is via 1 (cost 30), not direct (cost 50)
    """
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=100)
    G.add_edge(1, 2, key=0, ff_time_sec=20.0, edge_id=101)
    G.add_edge(0, 2, key=0, ff_time_sec=50.0, edge_id=102)
    return G


def _make_canonical_stub(graph: nx.MultiDiGraph):
     """Return a SimpleNamespace with a .graph attribute pointing to the given graph 
        acts as a stand in for Phase 2's CanonicalNetwork  """
     return types.SimpleNamespace(graph=graph)

# EdgeState tests

def test_edge_state_defaults():
    #EdgeState() should initialise with all four default values
    es = EdgeState()
    assert es.speed_multiplier == 1.0
    assert es.capacity_multiplier == 1.0
    assert es.storage_multiplier == 1.0
    assert es.flood_depth_m == 0.0
    assert es.occupancy == 0
    assert es.queue_count == 0


def test_edge_state_mutation():
   #edgeState fields should be independently mutable via direct assignment
    es = EdgeState()
    es.speed_multiplier = 0.5
    es.capacity_multiplier = 0.3
    es.occupancy = 7
    es.queue_count = 3
    assert es.speed_multiplier == 0.5
    assert es.capacity_multiplier == 0.3
    assert es.occupancy == 7
    assert es.queue_count == 3


# NetworkState initialisation tests

def test_network_state_coverage():
    #NetworkState should contain exactly one EdgeState per graph edge
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    assert len(ns._states) == 3
    assert isinstance(ns.get_edge_state(0, 1, 0), EdgeState)
    assert isinstance(ns.get_edge_state(1, 2, 0), EdgeState)
    assert isinstance(ns.get_edge_state(0, 2, 0), EdgeState)


def test_network_state_defaults_per_edge():
    #Each EdgeState in a fresh NetworkState should have default values
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    es = ns.get_edge_state(0, 1, 0)
    assert es.speed_multiplier == 1.0
    assert es.capacity_multiplier == 1.0
    assert es.occupancy == 0
    assert es.queue_count == 0



# NetworkState accessor / setter tests

def test_network_state_set_speed_multiplier():
    #set_speed_multiplier should update only the targeted edge
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_speed_multiplier(0, 1, 0, 0.5)
    assert ns.get_edge_state(0, 1, 0).speed_multiplier == 0.5


def test_network_state_set_capacity_multiplier():
    #set_capacity_multiplier should update only the targeted edge
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_capacity_multiplier(1, 2, 0, 0.3)
    assert ns.get_edge_state(1, 2, 0).capacity_multiplier == 0.3


def test_network_state_set_occupancy():
    #set_occupancy should update only the targeted edge
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_occupancy(0, 1, 0, 15)
    assert ns.get_edge_state(0, 1, 0).occupancy == 15


def test_network_state_set_queue_count():
    #set_queue_count should update only the targeted edge
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_queue_count(0, 2, 0, 8)
    assert ns.get_edge_state(0, 2, 0).queue_count == 8

# edge_id reverse lookup tests

def test_edge_id_to_key_lookup():
    #_edge_id_to_key should map each integer edge_id to its (u, v, key) tuple
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    assert ns._edge_id_to_key[100] == (0, 1, 0)
    assert ns._edge_id_to_key[101] == (1, 2, 0)
    assert ns._edge_id_to_key[102] == (0, 2, 0)


def test_edge_id_cast_from_float():
    #float edge_id values stored in graph data must be cast to int during init
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=100.0)  # float edge_id
    ns = NetworkState(_make_canonical_stub(G))
    assert ns._edge_id_to_key[100] == (0, 1, 0)


# NET-05: Routing cost function tests

import math  

def test_routing_cost_default():
    #Default state produces cost equal to ff_time_sec
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    cost_fn = ns.get_routing_cost_fn()
    assert cost_fn(0, 1, {0: {"ff_time_sec": 10.0}}) == 10.0
    assert cost_fn(1, 2, {0: {"ff_time_sec": 20.0}}) == 20.0
    assert cost_fn(0, 2, {0: {"ff_time_sec": 50.0}}) == 50.0


def test_speed_multiplier_affects_cost():
    #setting speed_multiplier=0.5 on an edge should double its routing cost
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_speed_multiplier(0, 1, 0, 0.5)
    cost_fn = ns.get_routing_cost_fn()
    # Edge (0,1,0): cost = 10.0 / 0.5 = 20.0
    assert cost_fn(0, 1, {0: {"ff_time_sec": 10.0}}) == 20.0
    # Unaffected edge (1,2,0): cost = 20.0 / 1.0 = 20.0
    assert cost_fn(1, 2, {0: {"ff_time_sec": 20.0}}) == 20.0


def test_closed_edge_infinite_cost():
    #setting speed_multiplier=0 on an edge should produce math.inf cost no zero division error
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    ns.set_speed_multiplier(0, 1, 0, 0.0)
    cost_fn = ns.get_routing_cost_fn()
    assert cost_fn(0, 1, {0: {"ff_time_sec": 10.0}}) == math.inf


def test_routing_cost_missing_state():
    #cost function returns math.inf for an edge not present in _states dict 
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    cost_fn = ns.get_routing_cost_fn()
    # Edge (99, 100, 0) does not exist in _states
    assert cost_fn(99, 100, {0: {"ff_time_sec": 5.0}}) == math.inf


def test_routing_cost_parallel_edges():
    #cost function returns minimum cost across all parallel edges between same nodes
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=200)
    G.add_edge(0, 1, key=1, ff_time_sec=30.0, edge_id=201)
    ns = NetworkState(_make_canonical_stub(G))
    cost_fn = ns.get_routing_cost_fn()
    # both open: min(10.0, 30.0) = 10.0
    assert cost_fn(0, 1, {0: {"ff_time_sec": 10.0}, 1: {"ff_time_sec": 30.0}}) == 10.0
    # close the cheaper edge (0, 1, 0): min(inf, 30.0) = 30.0
    ns.set_speed_multiplier(0, 1, 0, 0.0)
    assert cost_fn(0, 1, {0: {"ff_time_sec": 10.0}, 1: {"ff_time_sec": 30.0}}) == 30.0


def test_routing_avoids_closed_edge():
    #Full Dijkstra integration
    G = _make_synthetic_graph()
    ns = NetworkState(_make_canonical_stub(G))
    # Close the cheap (0->1) edge,  direct 0->1->2 route  becomes unavailable
    ns.set_speed_multiplier(0, 1, 0, 0.0)
    cost_fn = ns.get_routing_cost_fn()
    path = nx.dijkstra_path(G, 0, 2, weight=cost_fn)
    assert path == [0, 2], f"Expected [0, 2] but got {path}"
    # Restore and verify cheap route is selected again
    ns.set_speed_multiplier(0, 1, 0, 1.0)
    path = nx.dijkstra_path(G, 0, 2, weight=cost_fn)
    assert path == [0, 1, 2], f"Expected [0, 1, 2] but got {path}"


# Fixtures for intervention tests

@pytest.fixture
def network_state():
    #return a fresh NetworkState built from the synthetic 3 edge graph
    G = _make_synthetic_graph()
    return NetworkState(_make_canonical_stub(G))


@pytest.fixture
def first_edge_id(network_state):
    #return the first edge_id available in network_state._edge_id_to_key
    return next(iter(network_state._edge_id_to_key))


# NET-05: Intervention method tests

class TestCapacityAddition:
    def test_capacity_addition_multiplies(self, network_state, first_edge_id):
        #apply_capacity_addition multiplies capacity_multiplier by factor
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_capacity_addition(first_edge_id, 2.0)
        assert network_state.get_edge_state(u, v, key).capacity_multiplier == pytest.approx(2.0)

    def test_capacity_addition_stacks(self, network_state, first_edge_id):
        #τwo capacity additions multiply together
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_capacity_addition(first_edge_id, 2.0)
        network_state.apply_capacity_addition(first_edge_id, 1.5)
        assert network_state.get_edge_state(u, v, key).capacity_multiplier == pytest.approx(3.0)

    def test_capacity_addition_unknown_edge_raises(self, network_state):
        with pytest.raises(KeyError):
            network_state.apply_capacity_addition(99999, 2.0)


class TestInterventionClosure:
    def test_closure_sets_speed_zero(self, network_state, first_edge_id):
        #apply_intervention_closure sets speed_multiplier to 0
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_intervention_closure(first_edge_id)
        assert network_state.get_edge_state(u, v, key).speed_multiplier == 0.0

    def test_closure_tracked_in_set(self, network_state, first_edge_id):
       #apply_intervention_closure records edge_id in _intervention_closures
        network_state.apply_intervention_closure(first_edge_id)
        assert first_edge_id in network_state._intervention_closures

    def test_closure_unknown_edge_raises(self, network_state):
       #apply_intervention_closure on unknown edge_id raises KeyError
        with pytest.raises(KeyError):
            network_state.apply_intervention_closure(99999)


class TestFloodDepth:
    #apply_flood_depth sets depth on EdgeState and derives speed from depth

    def test_shallow_depth_reduces_speed(self, network_state, first_edge_id):
        #shallow flood (below deep threshold) keeps edge open but slows it
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_flood_depth(first_edge_id, 0.15)
        state = network_state.get_edge_state(u, v, key)
        assert state.flood_depth_m == pytest.approx(0.15)
        # open but slowed
        assert 0.0 < state.speed_multiplier < 1.0
        assert state.capacity_multiplier == pytest.approx(1.0)

    def test_deep_depth_closes_edge(self, network_state, first_edge_id):
        #deep flood at/above the deep threshold closes the edge
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_flood_depth(first_edge_id, 0.5)
        state = network_state.get_edge_state(u, v, key)
        assert state.flood_depth_m == pytest.approx(0.5)
        assert state.speed_multiplier == 0.0
        assert state.capacity_multiplier == 0.0

    def test_zero_depth_keeps_open(self, network_state, first_edge_id):
        #zero depth leaves the edge unaffected
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_flood_depth(first_edge_id, 0.0)
        state = network_state.get_edge_state(u, v, key)
        assert state.flood_depth_m == pytest.approx(0.0)
        assert state.speed_multiplier == pytest.approx(1.0)
        assert state.capacity_multiplier == pytest.approx(1.0)

    def test_unknown_edge_raises(self, network_state):
        with pytest.raises(KeyError):
            network_state.apply_flood_depth(99999, 0.2)


class TestRecoverEdge:
    #audit 4.4: closures are not permanent — water recedes and reopens the edge

    def test_recover_reopens_flooded_edge(self, network_state, first_edge_id):
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.apply_flood_depth(first_edge_id, 0.6)  # close it
        assert network_state.get_edge_state(u, v, key).speed_multiplier == 0.0

        network_state.recover_edge(first_edge_id)
        state = network_state.get_edge_state(u, v, key)
        assert state.flood_depth_m == pytest.approx(0.0)
        assert state.speed_multiplier == pytest.approx(1.0)
        assert state.capacity_multiplier == pytest.approx(1.0)

    def test_recover_unknown_edge_raises(self, network_state):
        with pytest.raises(KeyError):
            network_state.recover_edge(99999)


class TestInformationLag:
    #audit 3.2: agents with information_lag_ticks read a stale network snapshot

    def test_disabled_returns_live(self, network_state):
        # no configure_history -> always live _states
        assert network_state.lagged_states(5) is network_state._states

    def test_lagged_returns_stale_snapshot(self, network_state, first_edge_id):
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.configure_history(2)
        network_state.push_history()                     # snapshot: edge open
        network_state.set_speed_multiplier(u, v, key, 0.0)  # close it live

        live = network_state.lagged_states(0)
        stale = network_state.lagged_states(1)
        assert live[(u, v, key)].speed_multiplier == 0.0   # live: closed
        assert stale[(u, v, key)].speed_multiplier == 1.0  # stale: still open

    def test_lag_zero_is_live(self, network_state, first_edge_id):
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        network_state.configure_history(2)
        network_state.push_history()
        network_state.set_speed_multiplier(u, v, key, 0.0)
        assert network_state.lagged_states(0)[(u, v, key)].speed_multiplier == 0.0


class TestApplyIntervention:
    def test_empty_intervention_no_change(self, network_state, first_edge_id):
       #αpply_intervention with empty config leaves state unchanged
        from flood_evac.config.models import InterventionConfig
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        original_cap = network_state.get_edge_state(u, v, key).capacity_multiplier
        network_state.apply_intervention(InterventionConfig())
        assert network_state.get_edge_state(u, v, key).capacity_multiplier == original_cap

    def test_apply_closure_via_intervention(self, network_state, first_edge_id):
        #apply_intervention with closure list closes specified edge
        from flood_evac.config.models import InterventionConfig
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        config = InterventionConfig(closures=[first_edge_id])
        network_state.apply_intervention(config)
        assert network_state.get_edge_state(u, v, key).speed_multiplier == 0.0

    def test_contraflow_boosts_forward_and_tracks(self, network_state, first_edge_id):
        #apply_intervention with contraflow keeps forward edge open, boosts it, and tracks edge_id
        from flood_evac.config.models import InterventionConfig
        u, v, key = network_state._edge_id_to_key[first_edge_id]
        config = InterventionConfig(contraflow_edges=[first_edge_id])
        network_state.apply_intervention(config)
        state = network_state.get_edge_state(u, v, key)
        # forward edge stays open
        assert state.speed_multiplier != 0.0
        # capacity and storage boosted by default factor 2.0
        assert state.capacity_multiplier == pytest.approx(2.0)
        assert state.storage_multiplier == pytest.approx(2.0)
        # edge still tracked
        assert first_edge_id in network_state._contraflow_edges


def test_contraflow_closes_opposing_edge():
    #contraflow on (u,v) closes opposing (v,u), boosts (u,v) capacity and storage
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=100)
    G.add_edge(1, 0, key=0, ff_time_sec=10.0, edge_id=200)  # opposing carriageway
    ns = NetworkState(_make_canonical_stub(G))
    from flood_evac.config.models import InterventionConfig
    config = InterventionConfig(contraflow_edges=[100], contraflow_capacity_factor=3.0)
    ns.apply_intervention(config)
    fwd = ns.get_edge_state(0, 1, 0)
    opp = ns.get_edge_state(1, 0, 0)
    # forward edge open and boosted by factor
    assert fwd.speed_multiplier != 0.0
    assert fwd.capacity_multiplier == pytest.approx(3.0)
    assert fwd.storage_multiplier == pytest.approx(3.0)
    # opposing edge closed and recorded
    assert opp.speed_multiplier == 0.0
    assert (1, 0, 0) in ns._contraflow_reversed
    assert 100 in ns._contraflow_edges


def test_contraflow_no_opposing_edge_still_boosts():
    #no (v,u) edge: contraflow still boosts (u,v) and does not crash
    G = nx.MultiDiGraph()
    G.add_edge(0, 1, key=0, ff_time_sec=10.0, edge_id=100)
    ns = NetworkState(_make_canonical_stub(G))
    from flood_evac.config.models import InterventionConfig
    config = InterventionConfig(contraflow_edges=[100])
    ns.apply_intervention(config)
    fwd = ns.get_edge_state(0, 1, 0)
    assert fwd.speed_multiplier != 0.0
    assert fwd.capacity_multiplier == pytest.approx(2.0)
    assert fwd.storage_multiplier == pytest.approx(2.0)
    assert 100 in ns._contraflow_edges


def test_apply_intervention_emergency_links():
    import networkx as nx
    from flood_evac.network.state import NetworkState
    from flood_evac.config.models import InterventionConfig, EmergencyLink
    
    g = nx.MultiDiGraph()
    g.add_nodes_from([0, 1])
    class StubCanonical:
        graph = g
        
    ns = NetworkState(StubCanonical())
    cfg = InterventionConfig(
        emergency_links=[
            EmergencyLink(from_node=0, to_node=1, capacity_veh_per_hour=1000, speed_kph=50.0)
        ]
    )
    ns.apply_intervention(cfg)
    
    # Check edge added to graph
    assert g.has_edge(0, 1)
    data = g[0][1][0]
    assert data["capacity_veh_per_hour"] == 1000
    assert data["speed_kph"] == 50.0
    assert data["highway"] == "emergency"

    # audit 6.2: link has real length (not a 1 m teleport) and ff_time matches
    assert data["length_m"] == 100.0
    assert data["ff_time_sec"] == pytest.approx(100.0 / (50.0 * 1000 / 3600))

    # explicit length/lanes are honored
    cfg2 = InterventionConfig(
        emergency_links=[
            EmergencyLink(from_node=1, to_node=0, capacity_veh_per_hour=1000,
                          speed_kph=36.0, length_m=200.0, lanes_est=2.0)
        ]
    )
    ns.apply_intervention(cfg2)
    d2 = g[1][0][0]
    assert d2["length_m"] == 200.0
    assert d2["lanes_est"] == 2.0
    assert d2["ff_time_sec"] == pytest.approx(200.0 / (36.0 * 1000 / 3600))

    # Check EdgeState initialized
    assert (0, 1, 0) in ns._states
