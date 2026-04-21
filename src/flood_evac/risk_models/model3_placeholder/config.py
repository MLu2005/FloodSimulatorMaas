from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Model3Config:
    edges_path: str = "data/dtm/terrain_merged/output/edges_with_terrain_merged.parquet"
    out_path: str = "data/processed/risk/model3_placeholder.parquet"

