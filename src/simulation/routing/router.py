from __future__ import annotations
from dataclasses import dataclass
import networkx as nx

from simulation.world.models import RoadGraph

@dataclass
class Router:
    road: RoadGraph

    def shortest_path_nodes(self, src_node: int, dst_node: int, weight: str = "length") -> list[int]:
        # osmnx graphs mają często atrybut "length" w metrach
        return nx.shortest_path(self.road.graph, src_node, dst_node, weight=weight)
