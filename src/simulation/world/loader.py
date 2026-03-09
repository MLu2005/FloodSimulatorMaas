from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import pandas as pd

import networkx as nx
import osmnx as ox

from .models import RoadGraph, Stop

@dataclass(frozen=True)
class WorldData:
    road: RoadGraph
    stops: dict[str, Stop]

def load_road_graph(graphml_path: str | Path) -> RoadGraph:
    g = ox.load_graphml(filepath=str(graphml_path))
    # upewniamy się, że to DiGraph/Multigraph jak w osmnx
    return RoadGraph(graph=g)

def load_stops_mapped(csv_path: str | Path) -> dict[str, Stop]:
    df = pd.read_csv(csv_path)
    # wymagane kolumny (z Twoich skryptów): stop_id, stop_name, stop_lat, stop_lon, nearest_node
    required = {"stop_id", "stop_name", "stop_lat", "stop_lon"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Stops CSV missing columns: {missing}. Have: {list(df.columns)}")

    node_col = "nearest_node" if "nearest_node" in df.columns else None

    stops: dict[str, Stop] = {}
    for _, r in df.iterrows():
        stops[str(r["stop_id"])] = Stop(
            stop_id=str(r["stop_id"]),
            name=str(r["stop_name"]),
            lat=float(r["stop_lat"]),
            lon=float(r["stop_lon"]),
            graph_node=int(r[node_col]) if node_col and pd.notna(r[node_col]) else None
        )
    return stops

def load_world(graphml_path: str | Path, stops_mapped_csv: str | Path) -> WorldData:
    road = load_road_graph(graphml_path)
    stops = load_stops_mapped(stops_mapped_csv)
    return WorldData(road=road, stops=stops)
