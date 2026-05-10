from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RasterSource:
    source_key: str
    source_group: str  # ahn | flanders | wallonia | belgium
    path: Path
    crs: str
    nodata: float | None
    width: int
    height: int
    bounds: tuple[float, float, float, float]
    dtype: str

