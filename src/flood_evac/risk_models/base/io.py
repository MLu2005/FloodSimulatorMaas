from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

import pandas as pd


def read_nodes(path: str | Path) -> pd.DataFrame:
    return pd.read_parquet(Path(path))


def read_edges(path: str | Path) -> pd.DataFrame:
    return pd.read_parquet(Path(path))


def write_scores(df: pd.DataFrame, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return out


def resolve_existing_path(candidates: Iterable[str | Path]) -> Path:
    for candidate in candidates:
        p = Path(candidate)
        if p.exists():
            return p
    raise FileNotFoundError(f"No input file found among candidates: {[str(c) for c in candidates]}")


def require_columns(df: pd.DataFrame, required: list[str], dataset_name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{dataset_name} is missing required columns: {missing}")


def write_json(payload: dict, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out
