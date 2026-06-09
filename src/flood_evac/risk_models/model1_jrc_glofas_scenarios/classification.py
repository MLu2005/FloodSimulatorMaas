# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import numpy as np
import pandas as pd


def speed_multiplier_from_depth(depth_m: pd.Series, closure_depth_m: float) -> pd.Series:
    """Map depth to the same linear speed rule used by NetworkState.

    This is an audit/data-product mirror of the runtime simulation rule in
    flood_evac.network.state.speed_multiplier_from_depth. Generated scenario
    YAMLs should still pass raw ``depth_m`` through ``impact: flood`` so the
    simulation applies its single source of truth at runtime.
    """
    depth = depth_m.astype(float).clip(lower=0.0)
    speed = 1.0 - 0.9 * (depth / closure_depth_m)
    speed = speed.clip(lower=0.1, upper=1.0)
    speed = speed.mask(depth <= 0.0, 1.0)
    speed = speed.mask(depth >= closure_depth_m, 0.0)
    return speed.astype(float)


def classify_edge_impacts(edge_depths: pd.DataFrame, closure_depth_m: float) -> pd.DataFrame:
    """Classify sampled edge depths into operational impairment classes.

    Classes are descriptive outputs for inspection and scenario generation:
    open roads are dry, speed-constrained roads have shallow modeled flooding,
    and closed roads meet/exceed the vehicle passability threshold.
    """
    out = edge_depths.copy()
    depth = out["max_depth_m"].astype(float).fillna(0.0).clip(lower=0.0)
    classes = np.select(
        [
            depth <= 0.0,
            depth < closure_depth_m,
            depth >= closure_depth_m,
        ],
        [
            "open",
            "speed_constrained",
            "closed",
        ],
        default="open",
    )
    out["road_impairment_class"] = classes
    out["speed_multiplier"] = speed_multiplier_from_depth(depth, closure_depth_m)
    out["capacity_multiplier"] = np.where(depth >= closure_depth_m, 0.0, 1.0).astype(float)
    out["is_flooded"] = depth > 0.0
    out["is_closed"] = depth >= closure_depth_m
    out["closure_depth_m"] = float(closure_depth_m)
    return out


def summarize_impacts(edge_impacts: pd.DataFrame) -> pd.DataFrame:
    """Summarize road classes and depth statistics by return period."""
    rows: list[dict[str, object]] = []
    for rp, group in edge_impacts.groupby("rp", sort=False):
        depth = group["max_depth_m"].astype(float)
        positive = depth[depth > 0.0]
        counts = group["road_impairment_class"].value_counts()
        rows.append(
            {
                "rp": rp,
                "edges": int(len(group)),
                "open": int(counts.get("open", 0)),
                "speed_constrained": int(counts.get("speed_constrained", 0)),
                "closed": int(counts.get("closed", 0)),
                "flooded": int((depth > 0.0).sum()),
                "max_depth_m": float(depth.max()) if len(depth) else 0.0,
                "mean_positive_depth_m": float(positive.mean()) if len(positive) else 0.0,
                "p95_positive_depth_m": float(positive.quantile(0.95)) if len(positive) else 0.0,
            }
        )
    return pd.DataFrame(rows)
