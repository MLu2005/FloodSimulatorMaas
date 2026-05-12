from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from flood_evac.risk_models.base.io import read_edges, read_nodes, require_columns, resolve_existing_path
from flood_evac.risk_models.model1_static_susceptibility.config import Model1Config


@dataclass(frozen=True)
class LoadedInputs:
    nodes: pd.DataFrame
    edges: pd.DataFrame
    water: pd.DataFrame
    nodes_path: Path
    edges_path: Path
    water_path: Path


def load_inputs(cfg: Model1Config) -> LoadedInputs:
    nodes_path = resolve_existing_path(cfg.node_input_candidates)
    edges_path = resolve_existing_path(cfg.edge_input_candidates)
    water_path = resolve_existing_path(cfg.water_input_candidates)

    nodes = read_nodes(nodes_path)
    edges = read_edges(edges_path)
    water = pd.read_parquet(water_path)

    return LoadedInputs(
        nodes=nodes,
        edges=edges,
        water=water,
        nodes_path=nodes_path,
        edges_path=edges_path,
        water_path=water_path,
    )


def validate_inputs(nodes: pd.DataFrame, edges: pd.DataFrame, water: pd.DataFrame) -> None:
    require_columns(nodes, ["node_id", "z"], "nodes")
    if "geometry" not in nodes.columns and not {"x", "y"}.issubset(nodes.columns):
        raise ValueError("nodes must contain either geometry or both x and y columns")

    require_columns(edges, ["edge_id"], "edges")
    if not ({"u", "v"}.issubset(edges.columns) or {"source", "target"}.issubset(edges.columns)):
        raise ValueError("edges must contain either (u,v) or (source,target) columns")

    require_columns(water, ["geometry"], "water")

