# Tests for river-adjacent flood calculation (HAZ-04 extension)
"""
Tests for the river_adjacent module which calculates flood susceptibility
based on proximity to water bodies and network propagation.

Note: Spatial tests require precise WKB geometry matching. Core algorithm
tests use empty water files to fall back to elevation-only mode.
"""
import pytest


class TestCalculatePropagationDistance:
    """Tests for calculate_propagation_distance function."""

    def test_returns_zero_for_water_edges(self, tmp_path):
        """Water-adjacent edges have distance 0."""
        import pandas as pd
        
        # Simple linear network: 1 - 2 - 3 - 4
        edges_df = pd.DataFrame({
            "edge_id": [1, 2, 3],
            "u": [1, 2, 3],
            "v": [2, 3, 4],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_propagation_distance
        
        network = MockNetwork()
        water_edge_ids = {1}  # Edge 1 is water-adjacent
        
        result = calculate_propagation_distance(network, water_edge_ids)
        
        assert result[1] == 0  # Water edge has distance 0
        assert result[2] == 1  # Connected to water edge
        assert result[3] == 2  # Two hops from water

    def test_propagation_increases_with_distance(self, tmp_path):
        """Propagation distance increases as we move away from water."""
        import pandas as pd
        
        # Linear network: 1 - 2 - 3 - 4 - 5
        edges_df = pd.DataFrame({
            "edge_id": [1, 2, 3, 4],
            "u": [1, 2, 3, 4],
            "v": [2, 3, 4, 5],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_propagation_distance
        
        network = MockNetwork()
        water_edge_ids = {1}
        result = calculate_propagation_distance(network, water_edge_ids)
        
        # Verify propagation order: 0 -> 1 -> 2 -> 3
        assert result[1] == 0
        assert result[2] == 1
        assert result[3] == 2
        assert result[4] == 3

    def test_multiple_water_edges(self, tmp_path):
        """Multiple water-adjacent edges all start at distance 0."""
        import pandas as pd
        
        # Network: 1 - 2 - 3 - 4, with edges 1 and 3 as water-adjacent
        edges_df = pd.DataFrame({
            "edge_id": [1, 2, 3],
            "u": [1, 2, 3],
            "v": [2, 3, 4],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_propagation_distance
        
        network = MockNetwork()
        water_edge_ids = {1, 3}  # Two edges near water
        
        result = calculate_propagation_distance(network, water_edge_ids)
        
        assert result[1] == 0
        assert result[2] == 1
        assert result[3] == 0


class TestCalculateSusceptibility:
    """Tests for calculate_susceptibility function."""

    def test_returns_dict_with_all_edges(self, tmp_path):
        """Susceptibility is calculated for all edges with z_mean."""
        import pandas as pd
        
        # Create empty water file to force elevation_only mode
        edges_df = pd.DataFrame({
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 1],
            "z_mean": [5.0, 10.0],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_susceptibility
        
        network = MockNetwork()
        
        # Use empty water file so it falls back to elevation_only
        from shapely.geometry import LineString
        water_df = pd.DataFrame({
            "waterway": [],
            "natural": [],
            "name": [],
            "geometry": []
        })
        water_path = tmp_path / "water.parquet"
        water_df.to_parquet(water_path)
        
        result = calculate_susceptibility(
            network,
            water_parquet_path=str(water_path),
            max_distance_m=50.0
        )
        
        assert isinstance(result, dict)
        assert 1 in result
        assert 2 in result

    def test_lower_elevation_has_higher_susceptibility(self, tmp_path):
        """Edges with lower elevation have higher susceptibility scores."""
        import pandas as pd
        
        # Create empty water file to force elevation_only mode
        edges_df = pd.DataFrame({
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 3],
            "z_mean": [5.0, 15.0],  # Edge 1 is lower
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_susceptibility
        
        network = MockNetwork()
        
        # Use empty water file
        from shapely.geometry import LineString
        water_df = pd.DataFrame({
            "waterway": [],
            "natural": [],
            "name": [],
            "geometry": []
        })
        water_path = tmp_path / "water.parquet"
        water_df.to_parquet(water_path)
        
        result = calculate_susceptibility(
            network,
            water_parquet_path=str(water_path),
            max_distance_m=50.0
        )
        
        # Lower elevation (z=5) should have higher susceptibility than higher (z=15)
        assert result[1] > result[2], f"Edge 1 (z=5) should have higher susceptibility than edge 2 (z=15), got {result[1]} vs {result[2]}"

    def test_susceptibility_values_in_range(self, tmp_path):
        """All susceptibility values should be between 0.0 and 1.0."""
        import pandas as pd
        
        # Create empty water file to force elevation_only mode
        edges_df = pd.DataFrame({
            "edge_id": [1, 2, 3],
            "u": [1, 2, 3],
            "v": [2, 3, 1],
            "z_mean": [5.0, 10.0, 15.0],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_susceptibility
        
        network = MockNetwork()
        
        # Use empty water file
        from shapely.geometry import LineString
        water_df = pd.DataFrame({
            "waterway": [],
            "natural": [],
            "name": [],
            "geometry": []
        })
        water_path = tmp_path / "water.parquet"
        water_df.to_parquet(water_path)
        
        result = calculate_susceptibility(
            network,
            water_parquet_path=str(water_path),
            max_distance_m=50.0
        )
        
        for edge_id, sus in result.items():
            assert 0.0 <= sus <= 1.0, f"Edge {edge_id} has invalid susceptibility: {sus}"

    def test_fallback_to_elevation_only_when_no_z_mean(self, tmp_path):
        """When z_mean is missing for all edges, return uniform 0.5 scores."""
        import pandas as pd
        
        # Create empty water file
        edges_df = pd.DataFrame({
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 3],
        })
        
        class MockNetwork:
            def __init__(self):
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_susceptibility
        
        network = MockNetwork()
        
        # Use empty water file
        from shapely.geometry import LineString
        water_df = pd.DataFrame({
            "waterway": [],
            "natural": [],
            "name": [],
            "geometry": []
        })
        water_path = tmp_path / "water.parquet"
        water_df.to_parquet(water_path)
        
        result = calculate_susceptibility(
            network,
            water_parquet_path=str(water_path),
            max_distance_m=50.0
        )
        
        # All edges should have 0.5 susceptibility (fallback when no z_mean)
        assert result[1] == 0.5
        assert result[2] == 0.5

    def test_empty_water_falls_back_to_elevation_only(self, tmp_path):
        """When find_river_adjacent_edges returns empty set, use elevation_only."""
        import pandas as pd
        
        # Create water file with far-away geometry
        from shapely.geometry import LineString
        water_geom = LineString([(100, 100), (101, 101)])
        water_df = pd.DataFrame({
            "waterway": ["river"],
            "natural": [None],
            "name": ["Test River"],
            "geometry": [water_geom.wkb]
        })
        water_path = tmp_path / "water.parquet"
        water_df.to_parquet(water_path)
        
        edges_df = pd.DataFrame({
            "edge_id": [1, 2],
            "u": [1, 2],
            "v": [2, 3],
            "z_mean": [5.0, 15.0],  # Edge 1 is lower
        })
        
        class MockNetwork:
            def __init__(self):
                self.nodes_df = pd.DataFrame({
                    "node_id": [1, 2, 3],
                    "x": [0.0, 1.0, 2.0],
                    "y": [0.0, 0.0, 0.0]
                })
                self.edges_df = edges_df
        
        from flood_evac.hazard.river_adjacent import calculate_susceptibility
        
        network = MockNetwork()
        
        result = calculate_susceptibility(
            network,
            water_parquet_path=str(water_path),
            max_distance_m=50.0
        )
        
        # Should have elevation-based susceptibility (lower = higher)
        assert result[1] > result[2], "Edge 1 (z=5) should have higher susceptibility than edge 2 (z=15)"
