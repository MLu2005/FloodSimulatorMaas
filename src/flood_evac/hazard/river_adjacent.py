"""
Alexander

The River-Adjacent Flood Calculator

This module calculates flood susceptibility based on proximity to water bodies
and network propagation. It implements a realistic flood progression where:

1. Edges directly adjacent to rivers/canals are most susceptible
2. Flood risk propagates outward through the network (BFS)
3. Each hop away from water reduces susceptibility
4. Elevation (z_mean) is still considered within each propagation tier

The result is a more realistic flood pattern that starts near water bodies
and spreads through the network, mimicking real-world flood behavior.
"""
from __future__ import annotations

import math
from collections import deque
from typing import TYPE_CHECKING

import pandas as pd
from shapely.geometry import LineString, MultiLineString, Polygon, shape
from shapely import wkb

if TYPE_CHECKING:
    from flood_evac.network.loader import CanonicalNetwork


# Default maximum distance (meters) to consider an edge "river-adjacent"
DEFAULT_RIVER_DISTANCE_M = 50.0


def find_river_adjacent_edges(
    network: "CanonicalNetwork",
    water_parquet_path: str,
    max_distance_m: float = DEFAULT_RIVER_DISTANCE_M,
) -> set[int]:
    """
    Find all edges that are within max_distance_m of any water body.
    
    Args:
        network: The canonical road network with edges and nodes
        water_parquet_path: Path to the water layer parquet file
        max_distance_m: Maximum distance in meters to consider adjacent
        
    Returns:
        Set of edge_ids that are near water
    """
    # Load water geometries from parquet
    df = pd.read_parquet(water_parquet_path)
    
    # Collect all water geometries as Shapely objects
    water_geometries = []
    for geom_str in df["geometry"]:
        try:
            # Parquet stores geometry as bytes in WKB format
            if isinstance(geom_str, bytes):
                geom = wkb.loads(geom_str)
            elif isinstance(geom_str, dict):
                # GeoJSON-like dict
                geom = shape(geom_str)
            else:
                # Already a shapely geometry
                geom = geom_str
            water_geometries.append(geom)
        except Exception:
            continue
    
    if not water_geometries:
        return set()
    
    # Build node position lookup
    nodes_df = network.nodes_df
    node_positions = {}
    for _, row in nodes_df.iterrows():
        if "x" in row and "y" in row:
            node_positions[int(row["node_id"])] = (row["x"], row["y"])
    
    # For each edge, check if any point on the edge is near water
    adjacent_edges = set()
    
    edges_df = network.edges_df
    for _, row in edges_df.iterrows():
        edge_id = int(row["edge_id"])
        
        # Get the edge geometry (LineString)
        try:
            geom_str = row["geometry"]
            if isinstance(geom_str, bytes):
                edge_geom = wkb.loads(geom_str)
            elif isinstance(geom_str, str):
                # WKT format
                from shapely import wkt
                edge_geom = wkt.loads(geom_str)
            else:
                edge_geom = geom_str
            
            # Check minimum distance to any water body
            min_dist = float("inf")
            for water_geom in water_geometries:
                try:
                    dist = edge_geom.distance(water_geom)
                    if dist < min_dist:
                        min_dist = dist
                except Exception:
                    continue
            
            if min_dist <= max_distance_m:
                adjacent_edges.add(edge_id)
        except Exception:
            continue
    
    return adjacent_edges


def calculate_propagation_distance(
    network: "CanonicalNetwork",
    water_edge_ids: set[int],
) -> dict[int, int]:
    """
    Calculate BFS propagation distance from river-adjacent edges.
    
    Args:
        network: The canonical road network
        water_edge_ids: Set of edge_ids that are directly adjacent to water
        
    Returns:
        Dictionary mapping edge_id -> distance from nearest water (0 = directly adjacent)
    """
    edges_df = network.edges_df
    
    # Build adjacency for edges (edges share nodes)
    edge_to_nodes: dict[int, set[int]] = {}
    node_to_edges: dict[int, list[int]] = {}
    
    for _, row in edges_df.iterrows():
        edge_id = int(row["edge_id"])
        u = int(row["u"])
        v = int(row["v"])
        
        edge_to_nodes[edge_id] = {u, v}
        
        if u not in node_to_edges:
            node_to_edges[u] = []
        if v not in node_to_edges:
            node_to_edges[v] = []
        node_to_edges[u].append(edge_id)
        node_to_edges[v].append(edge_id)
    
    # BFS from all river-adjacent edges
    distances: dict[int, int] = {}
    queue = deque()
    
    # Initialize with water-adjacent edges (distance 0)
    for edge_id in water_edge_ids:
        distances[edge_id] = 0
        queue.append(edge_id)
    
    # Also add edges connected to water-adjacent nodes (distance 1)
    for edge_id in water_edge_ids:
        nodes = edge_to_nodes.get(edge_id, set())
        for node in nodes:
            for connected_edge in node_to_edges.get(node, []):
                if connected_edge not in distances:
                    distances[connected_edge] = 1
                    queue.append(connected_edge)
    
    # BFS propagation
    while queue:
        current = queue.popleft()
        current_dist = distances[current]
        
        # Get nodes of current edge
        current_nodes = edge_to_nodes.get(current, set())
        
        # Find all edges connected to these nodes
        for node in current_nodes:
            for neighbor_edge in node_to_edges.get(node, []):
                if neighbor_edge not in distances:
                    # New edge found - propagation distance is current + 1
                    new_dist = current_dist + 1
                    distances[neighbor_edge] = new_dist
                    queue.append(neighbor_edge)
    
    return distances


def calculate_susceptibility(
    network: "CanonicalNetwork",
    water_parquet_path: str = "data/layers/water.parquet",
    max_distance_m: float = DEFAULT_RIVER_DISTANCE_M,
) -> dict[int, float]:
    """
    Calculate flood susceptibility for all edges.
    
    Algorithm:
    1. Find edges directly adjacent to water (distance 0)
    2. BFS propagation outward, incrementing distance
    3. Base susceptibility = 1.0 - z_normalized (lower elevation = higher)
    4. Apply distance decay: susceptibility *= (1 - distance * decay_factor)
    
    Args:
        network: The canonical road network
        water_parquet_path: Path to water layer data
        max_distance_m: Distance threshold for river-adjacent
        
    Returns:
        Dictionary mapping edge_id -> susceptibility (0.0 to 1.0)
    """
    # Find river-adjacent edges
    water_edge_ids = find_river_adjacent_edges(network, water_parquet_path, max_distance_m)
    
    if not water_edge_ids:
        # Fallback: use elevation-only susceptibility
        return calculate_elevation_only_susceptibility(network)
    
    # Calculate BFS propagation distances
    distances = calculate_propagation_distance(network, water_edge_ids)
    
    # Get elevation data for all edges
    edges_df = network.edges_df
    
    # Calculate z statistics from terrain data if available
    z_values: dict[int, float] = {}
    if "z_mean" in edges_df.columns:
        for _, row in edges_df.iterrows():
            edge_id = int(row["edge_id"])
            z_mean = row.get("z_mean")
            if pd.notna(z_mean):
                z_values[edge_id] = float(z_mean)
    
    if not z_values:
        # Fallback: uniform elevation for all edges
        susceptibility = {}
        for _, row in network.edges_df.iterrows():
            edge_id = int(row["edge_id"])
            susceptibility[edge_id] = 0.5
        return susceptibility
    
    # Calculate normalized elevation (0 = lowest, 1 = highest)
    z_min = min(z_values.values())
    z_max = max(z_values.values())
    
    # Decay factor for distance-based susceptibility reduction
    # Each hop away reduces susceptibility by 10%
    DECAY_FACTOR = 0.10
    
    susceptibility: dict[int, float] = {}
    
    for edge_id in z_values.keys():
        z_mean = z_values[edge_id]
        
        # Base susceptibility from elevation (lower = more susceptible)
        z_normalized = (z_mean - z_min) / (z_max - z_min) if z_max != z_min else 0.5
        base_susceptibility = 1.0 - z_normalized
        
        # Get propagation distance (default to large number if not reached)
        dist = distances.get(edge_id, 999)
        
        # Apply distance decay
        decay_multiplier = max(0.1, 1.0 - dist * DECAY_FACTOR)
        
        # Combined susceptibility
        final_susceptibility = base_susceptibility * decay_multiplier
        
        # Cap to [0.0, 1.0]
        final_susceptibility = max(0.0, min(1.0, final_susceptibility))
        
        susceptibility[edge_id] = round(final_susceptibility, 6)
    
    return susceptibility


def calculate_elevation_only_susceptibility(
    network: "CanonicalNetwork",
) -> dict[int, float]:
    """
    Fallback susceptibility calculation using only elevation.
    
    Used when no water data is available or all edges are far from water.
    """
    edges_df = network.edges_df
    
    if "z_mean" not in edges_df.columns:
        # No elevation data - return uniform 0.5 for all edges
        susceptibility = {}
        for _, row in edges_df.iterrows():
            edge_id = int(row["edge_id"])
            susceptibility[edge_id] = 0.5
        return susceptibility
    
    z_values: dict[int, float] = {}
    for _, row in edges_df.iterrows():
        edge_id = int(row["edge_id"])
        z_mean = row.get("z_mean")
        if pd.notna(z_mean):
            z_values[edge_id] = float(z_mean)
    
    if not z_values:
        # No valid elevation values - return uniform 0.5 for all edges
        susceptibility = {}
        for _, row in edges_df.iterrows():
            edge_id = int(row["edge_id"])
            susceptibility[edge_id] = 0.5
        return susceptibility
    
    z_min = min(z_values.values())
    z_max = max(z_values.values())
    
    susceptibility: dict[int, float] = {}
    for edge_id, z_mean in z_values.items():
        z_normalized = (z_mean - z_min) / (z_max - z_min) if z_max != z_min else 0.5
        base_susceptibility = 1.0 - z_normalized
        susceptibility[edge_id] = round(base_susceptibility, 6)
    
    return susceptibility
