"""
Canonical road network loader for the flood evacuation simulation engine

Loads Maastricht road network from parquet files into a mutable NetworkX
MultiDiGraph. The graph is mutable for pre-simulation structural interventions
like emergency links

TODO (for later):
- Geometry attributes (not needed for mesoscopic simulation)
- Bridge/tunnel semantic flags (not used in v1 routing or movement)
"""
from __future__ import annotations

from pathlib import Path

import networkx as nx
import pandas as pd


class NetworkLoadError(Exception):
    """Raised when the canonical network cannot be loaded or validated

    Covers: missing parquet files, schema mismatch, scenario node validation
    failures. Callers catch this single exception type for all network
    loading errors
    """


class CanonicalNetwork:
    """Immutable road network loaded from canonical parquet files

    Builds a NetworkX MultiDiGraph from nodes.parquet and edges.parquet.
    The graph is mutable for pre-simulation structural interventions like
    emergency links

    Edge attributes loaded (7 attributes per edge):
    - edge_id: int, unique edge identifier
    - length_m: float, edge length in meters (renamed from parquet 'length')
    - ff_time_sec: float, free-flow travel time in seconds (pre-computed)
    - speed_kph: float, free-flow speed in km/h
    - highway: str, OSM highway classification
    - lanes_est: float, estimated lane count
    - capacity_veh_per_hour: float, estimated vehicle capacity per hour

    Node attributes loaded (2 attributes per node):
    - x: float, projected x coordinate
    - y: float, projected y coordinate

    Args:
        nodes_path: Path to nodes.parquet (4,369 rows expected for Maastricht)
        edges_path: Path to edges.parquet (10,581 rows expected for Maastricht)

    Raises:
        NetworkLoadError: If parquet files are missing or cannot be read
    """

    _EDGE_COLUMNS = [
        "u", "v", "key", "edge_id", "length", "ff_time_sec",
        "speed_kph", "highway", "lanes_est", "capacity_veh_per_hour",
    ]

    # writer: Omar
    def __init__(self, nodes_path: str | Path, edges_path: str | Path) -> None:
        nodes_path = Path(nodes_path)
        edges_path = Path(edges_path)

        try:
            nodes_df = pd.read_parquet(nodes_path, columns=["node_id", "x", "y"])
        except FileNotFoundError:
            raise NetworkLoadError(f"Nodes parquet not found: {nodes_path}") from None
        except Exception as exc:
            raise NetworkLoadError(f"Failed to read nodes parquet: {exc}") from exc

        try:
            edges_df = pd.read_parquet(edges_path, columns=self._EDGE_COLUMNS)
        except FileNotFoundError:
            raise NetworkLoadError(f"Edges parquet not found: {edges_path}") from None
        except Exception as exc:
            raise NetworkLoadError(f"Failed to read edges parquet: {exc}") from exc

        G = nx.MultiDiGraph()

        G.add_nodes_from([
            (r["node_id"], {"x": r["x"], "y": r["y"]})
            for r in nodes_df.to_dict("records")
        ])

        G.add_edges_from([
            (r["u"], r["v"], r["key"], {
                "edge_id": r["edge_id"],
                "length_m": r["length"],       # rename: parquet col is 'length'
                "ff_time_sec": r["ff_time_sec"],
                "speed_kph": r["speed_kph"],
                "highway": r["highway"],
                "lanes_est": r["lanes_est"],
                "capacity_veh_per_hour": r["capacity_veh_per_hour"],
            })
            for r in edges_df.to_dict("records")
        ])

        self._graph = G

    @property
    # writer: Omar
    def graph(self) -> nx.MultiDiGraph:
        """The MultiDiGraph. Mutable for pre-simulation structural interventions."""
        return self._graph

    @property
    # writer: Omar
    def node_count(self) -> int:
        """Number of nodes in the canonical network."""
        return self._graph.number_of_nodes()

    @property
    # writer: Omar
    def edge_count(self) -> int:
        """Number of edges in the canonical network."""
        return self._graph.number_of_edges()

    @property
    def nodes_df(self) -> pd.DataFrame:
        """DataFrame of node attributes (node_id, x, y)."""
        nodes_data = [
            {"node_id": nid, "x": data["x"], "y": data["y"]}
            for nid, data in self._graph.nodes(data=True)
        ]
        return pd.DataFrame(nodes_data)

    @property
    def edges_df(self) -> pd.DataFrame:
        """DataFrame of edge attributes (u, v, key, edge_id, length_m, ff_time_sec, speed_kph, highway, lanes_est, capacity_veh_per_hour)."""
        edges_data = []
        for u, v, key, data in self._graph.edges(data=True, keys=True):
            edges_data.append({
                "u": u,
                "v": v,
                "key": key,
                "edge_id": data.get("edge_id"),
                "length_m": data.get("length_m"),
                "ff_time_sec": data.get("ff_time_sec"),
                "speed_kph": data.get("speed_kph"),
                "highway": data.get("highway"),
                "lanes_est": data.get("lanes_est"),
                "capacity_veh_per_hour": data.get("capacity_veh_per_hour"),
            })
        return pd.DataFrame(edges_data)

    # writer: Omar
    def validate_exits(self, exit_node_ids: list[int]) -> None:
        """Validate that exit nodes exist and are topologically reachable

        Checks two conditions for each exit node:
        1) Existence: the node_id must be in the graph
        2) Reachability: the node must have at least one incoming edge
           (in_degree > 0); nodes with no incoming edges cannot be reached
           by any evacuee

        Called by the simulation factory before starting the tick loop
        Not called during CanonicalNetwork construction -- exit validation
        requires the scenario config which arrives separately

        Args:
            exit_node_ids: List of node IDs to validate as exit nodes

        Raises:
            NetworkLoadError: If any exit node is missing or unreachable
        """
        G = self._graph
        missing = [nid for nid in exit_node_ids if nid not in G.nodes()]
        if missing:
            raise NetworkLoadError(
                f"Exit nodes not found in graph: {missing}"
            )
        unreachable = [nid for nid in exit_node_ids if G.in_degree(nid) == 0]
        if unreachable:
            raise NetworkLoadError(
                f"Exit nodes unreachable (no incoming edges): {unreachable}"
            )

    def validate_origins(self, origin_node_ids: list[int]) -> None:
        """Validate that all demand origins exist in the loaded graph.

        Args:
            origin_node_ids: List of demand origin node IDs from the scenario

        Raises:
            NetworkLoadError: If any origin node is missing from the graph
        """
        G = self._graph
        missing = [nid for nid in origin_node_ids if nid not in G.nodes()]
        if missing:
            raise NetworkLoadError(
                f"Demand origin nodes not found in graph: {missing}"
            )
