from __future__ import annotations

import pandas as pd

from flood_evac.risk_models.base.classification import classify_score
from flood_evac.risk_models.base.spatial import safe_normalize


def score_edges(features_df: pd.DataFrame) -> pd.DataFrame:
    """Stub scoring for model 2."""
    out = features_df.copy()
    if "edge_id" not in out.columns:
        out = out.reset_index(drop=False).rename(columns={"index": "edge_id"})
    raw = pd.Series([0.5] * len(out), index=out.index, dtype=float)
    out["risk_score"] = safe_normalize(raw)
    out["risk_class"] = out["risk_score"].map(classify_score)
    return out

