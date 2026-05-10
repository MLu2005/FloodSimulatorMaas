from __future__ import annotations

from typing import Sequence

import pandas as pd

CLASS_LABELS = ["very_low", "low", "medium", "high", "very_high"]

def classify_score(score: float) -> str:
    """Map a normalized score in [0, 1] to a coarse risk class."""
    if score >= 0.8:
        return "very_high"
    if score >= 0.6:
        return "high"
    if score >= 0.4:
        return "medium"
    if score >= 0.2:
        return "low"
    return "very_low"


def classify_scores(
    scores: pd.Series,
    method: str = "quantile",
    fixed_thresholds: Sequence[float] | None = None,
) -> pd.Series:
    """Classify continuous susceptibility scores into 5 ordered classes."""
    method_l = method.lower()
    s = scores.astype(float).clip(0.0, 1.0)

    if method_l == "fixed":
        thresholds = list(fixed_thresholds or [0.2, 0.4, 0.6, 0.8])
        if len(thresholds) != 4:
            raise ValueError("fixed_thresholds must contain exactly 4 values")
        bins = [float("-inf"), *thresholds, float("inf")]
        return pd.cut(s, bins=bins, labels=CLASS_LABELS, include_lowest=True).astype(str)

    if method_l == "jenks":
        try:
            import mapclassify  # type: ignore

            clf = mapclassify.NaturalBreaks(s.to_numpy(), k=5)
            idx = pd.Series(clf.yb, index=s.index).clip(lower=0, upper=4)
            return idx.map(dict(enumerate(CLASS_LABELS))).astype(str)
        except Exception:
            method_l = "quantile"

    if method_l != "quantile":
        raise ValueError(f"Unsupported classification method: {method}")

    # Rank-based quantiles avoid failures when many duplicate values exist.
    q = s.rank(method="average", pct=True)
    bins = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
    return pd.cut(q, bins=bins, labels=CLASS_LABELS, include_lowest=True).astype(str)
