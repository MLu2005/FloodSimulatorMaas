from __future__ import annotations

from collections import Counter
from typing import Iterable

import pandas as pd


def summarize_scores(classes: Iterable[str]) -> dict[str, int]:
    """Return class-count diagnostics for quick sanity checks."""
    return dict(Counter(classes))


def score_distribution(scores: pd.Series) -> dict[str, float]:
    s = scores.astype(float)
    return {
        "min": float(s.min()),
        "max": float(s.max()),
        "mean": float(s.mean()),
        "median": float(s.median()),
        "std": float(s.std(ddof=0)),
        "p10": float(s.quantile(0.10)),
        "p25": float(s.quantile(0.25)),
        "p75": float(s.quantile(0.75)),
        "p90": float(s.quantile(0.90)),
    }


def top_n_records(
    df: pd.DataFrame,
    id_col: str,
    score_col: str,
    class_col: str,
    n: int = 20,
) -> list[dict[str, object]]:
    cols = [id_col, score_col, class_col]
    top = df.sort_values(score_col, ascending=False).head(n)[cols].copy()
    return top.to_dict(orient="records")
