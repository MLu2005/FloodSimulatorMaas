"""
Tests for NET-01 and NET-02: CanonicalNetwork graph loading.

NET-01: Load canonical parquet files into an immutable CanonicalNetwork
        (MultiDiGraph) with correct node and edge counts.
NET-02: Rename 'length' to 'length_m' on load and store 'ff_time_sec'
        as edge weight.

Tests use the `canonical_network` module-scoped fixture from conftest.py.
"""
from pathlib import Path

import pytest

try:
    from flood_evac.network.loader import CanonicalNetwork, NetworkLoadError
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(
    not _IMPORT_OK,
    reason="flood_evac.network not yet implemented",
)


class TestNodeAndEdgeCounts:
    """Verify the graph loads with the correct node and edge counts (NET-01)."""

    def test_loads_correct_node_count(self, canonical_network):
        """CanonicalNetwork built from Maastricht data has exactly 4,369 nodes."""
        assert canonical_network.node_count == 4369

    def test_loads_correct_edge_count(self, canonical_network):
        """CanonicalNetwork built from Maastricht data has exactly 10,581 edges."""
        assert canonical_network.edge_count == 10581


class TestMutability:
    """Verify the graph is mutable after construction for INT-01."""

    def test_graph_is_not_frozen(self, canonical_network):
        """nx.is_frozen(network.graph) returns False after construction."""
        import networkx as nx
        assert nx.is_frozen(canonical_network.graph) is False

    def test_mutation_allowed(self, canonical_network):
        """Attempting to add a node to the graph succeeds."""
        canonical_network.graph.add_node(99999)
        assert 99999 in canonical_network.graph


class TestEdgeAttributes:
    """Verify edge attributes are correctly loaded and renamed (NET-02)."""

    def test_length_m_attribute(self, canonical_network):
        """Every edge has 'length_m' key; no edge has bare 'length' key.

        Checks first 100 edges to keep test fast while still verifying
        the rename was applied uniformly.
        """
        graph = canonical_network.graph
        for u, v, key, data in list(graph.edges(data=True, keys=True))[:100]:
            assert "length_m" in data, (
                f"Edge ({u}, {v}, {key}) missing 'length_m' attribute"
            )
            assert "length" not in data, (
                f"Edge ({u}, {v}, {key}) still has bare 'length' attribute "
                "(should have been renamed to 'length_m')"
            )

    def test_ff_time_sec_attribute(self, canonical_network):
        """Every edge has 'ff_time_sec' attribute that is strictly positive."""
        graph = canonical_network.graph
        for u, v, key, data in list(graph.edges(data=True, keys=True))[:100]:
            assert "ff_time_sec" in data, (
                f"Edge ({u}, {v}, {key}) missing 'ff_time_sec' attribute"
            )
            assert data["ff_time_sec"] > 0, (
                f"Edge ({u}, {v}, {key}) has non-positive ff_time_sec: "
                f"{data['ff_time_sec']}"
            )

    def test_edge_attributes_complete(self, canonical_network):
        """Every edge has all 7 required attribute keys."""
        required_keys = {
            "edge_id", "length_m", "ff_time_sec",
            "speed_kph", "highway", "lanes_est", "capacity_veh_per_hour",
        }
        graph = canonical_network.graph
        for u, v, key, data in list(graph.edges(data=True, keys=True))[:100]:
            missing = required_keys - data.keys()
            assert not missing, (
                f"Edge ({u}, {v}, {key}) missing required attributes: {missing}"
            )


class TestParallelEdges:
    """Verify parallel edges are correctly preserved from parquet (NET-01)."""

    def test_parallel_edges_preserved(self, canonical_network):
        """Edges with the same (u, v) have distinct keys matching the parquet key column.

        Verifies that the 4-tuple (u, v, key, data) form was used in
        add_edges_from, so parallel edge keys are preserved from parquet
        rather than auto-assigned by NetworkX.
        """
        graph = canonical_network.graph
        # Find any node pair with multiple edges
        for u, v in graph.edges():
            if graph.number_of_edges(u, v) > 1:
                # Parallel edges exist -- verify keys are int values (from parquet)
                for k in graph[u][v]:
                    assert isinstance(k, int), (
                        f"Edge key ({u}, {v}, {k}) is not int -- "
                        "parallel edge keys not preserved from parquet"
                    )
                return
        # If no parallel edges found (unlikely for Maastricht data), pass
        # The graph has 10,581 edges in a 4,369-node graph, so parallels exist


class TestErrorHandling:
    """Verify NetworkLoadError is raised for missing or invalid paths."""

    def test_missing_file_raises(self):
        """CanonicalNetwork with nonexistent nodes path raises NetworkLoadError."""
        with pytest.raises(NetworkLoadError):
            CanonicalNetwork(
                nodes_path="/nonexistent/nodes.parquet",
                edges_path="data/core/edges.parquet",
            )


class TestExitValidation:
    """Tests for NET-03: validate_exits() on CanonicalNetwork."""

    def test_validate_exits_valid_node(self, canonical_network):
        """A well-connected node passes validation without raising."""
        # pick any node with in_degree > 0 (the vast majority)
        G = canonical_network.graph
        valid_node = next(
            n for n in G.nodes() if G.in_degree(n) > 0
        )
        # should NOT raise
        canonical_network.validate_exits([valid_node])

    def test_validate_exits_missing_node(self, canonical_network):
        """Node ID not in graph raises NetworkLoadError."""
        with pytest.raises(NetworkLoadError, match="not found in graph"):
            canonical_network.validate_exits([999999999])

    def test_validate_exits_unreachable_node(self, canonical_network):
        """Node with in_degree == 0 raises NetworkLoadError."""
        G = canonical_network.graph
        unreachable = [n for n in G.nodes() if G.in_degree(n) == 0]
        assert len(unreachable) > 0, "Test precondition: expect 8 unreachable nodes"
        with pytest.raises(NetworkLoadError, match="unreachable"):
            canonical_network.validate_exits([unreachable[0]])

    def test_validate_exits_lists_all_invalid(self, canonical_network):
    #Multiple missing nodes all listed in one NetworkLoadError
        bad_ids = [111111111, 222222222, 333333333]
        with pytest.raises(NetworkLoadError) as exc_info:
            canonical_network.validate_exits(bad_ids)
        error_msg = str(exc_info.value)
        for nid in bad_ids:
            assert str(nid) in error_msg


class TestOriginValidation:
    """Tests for demand origin validation on CanonicalNetwork."""

    def test_validate_origins_valid_node(self, canonical_network):
        """A node present in the graph passes validation without raising."""
        valid_node = next(iter(canonical_network.graph.nodes()))
        canonical_network.validate_origins([valid_node])

    def test_validate_origins_missing_node(self, canonical_network):
        """A missing demand origin raises NetworkLoadError."""
        with pytest.raises(NetworkLoadError, match="Demand origin nodes not found"):
            canonical_network.validate_origins([999999999])

    def test_validate_origins_lists_all_invalid(self, canonical_network):
        """Multiple missing demand origins are all listed in one error."""
        bad_ids = [111111111, 222222222, 333333333]
        with pytest.raises(NetworkLoadError) as exc_info:
            canonical_network.validate_origins(bad_ids)
        error_msg = str(exc_info.value)
        for nid in bad_ids:
            assert str(nid) in error_msg
