"""Statistics for experiment aggregation: CI and nonparametric significance."""
from __future__ import annotations

import math
from itertools import combinations

import numpy as np
import pandas as pd
from scipy import stats as _sp


# writer: Omar
def _clean(values) -> np.ndarray:
    """Drop None/NaN and return a float array."""
    out = []
    for v in values:
        if v is None:
            continue
        try:
            fv = float(v)
        except (TypeError, ValueError):
            continue
        if math.isnan(fv):
            continue
        out.append(fv)
    return np.asarray(out, dtype=float)


# writer: Omar
def mean_ci(values, confidence: float = 0.95) -> tuple[float, float, float]:
    """Return (mean, ci_low, ci_high) using a Student-t interval.

    Single value -> zero-width interval. Empty -> all NaN.
    """
    arr = _clean(values)
    n = arr.size
    if n == 0:
        return (float("nan"), float("nan"), float("nan"))
    mean = float(arr.mean())
    if n == 1:
        return (mean, mean, mean)
    sem = float(_sp.sem(arr))
    half = sem * float(_sp.t.ppf((1.0 + confidence) / 2.0, n - 1))
    return (mean, mean - half, mean + half)


# writer: Omar
def summarize_groups(
    df: pd.DataFrame,
    group_cols: list[str],
    value_col: str,
    confidence: float = 0.95,
) -> pd.DataFrame:
    """One row per group with mean, ci_lo, ci_hi, std, n."""
    rows: list[dict] = []
    for keys, group in df.groupby(group_cols, dropna=False):
        vals = _clean(group[value_col].tolist())
        mean, lo, hi = mean_ci(vals, confidence)
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = dict(zip(group_cols, keys))
        # n = runs that fed the mean (non-NaN). n_total = all runs in group.
        # cleared_fraction exposes censoring: mean is over n of n_total runs.
        n_total = len(group)
        row.update(
            mean=mean,
            ci_lo=lo,
            ci_hi=hi,
            std=float(np.std(vals, ddof=1)) if vals.size > 1 else 0.0,
            n=int(vals.size),
            n_total=int(n_total),
            cleared_fraction=(vals.size / n_total) if n_total else float("nan"),
        )
        rows.append(row)
    return pd.DataFrame(rows)


# writer: Omar
def mann_whitney(a, b) -> tuple[float, float]:
    """Two-sided Mann-Whitney U. Returns (U, p)."""
    arr_a, arr_b = _clean(a), _clean(b)
    res = _sp.mannwhitneyu(arr_a, arr_b, alternative="two-sided")
    return (float(res.statistic), float(res.pvalue))


# writer: Omar
def kruskal(*groups) -> tuple[float, float]:
    """Kruskal-Wallis H across 2+ groups. Returns (H, p)."""
    cleaned = [_clean(g) for g in groups]
    res = _sp.kruskal(*cleaned)
    return (float(res.statistic), float(res.pvalue))


# writer: Omar
def holm_correction(pvalues) -> list[float]:
    """Holm-Bonferroni step-down adjustment. Order preserved."""
    p = np.asarray(pvalues, dtype=float)
    m = p.size
    if m == 0:
        return []
    order = np.argsort(p)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * float(p[idx]))
        adj[idx] = min(running, 1.0)
    return adj.tolist()


# writer: Omar
def pairwise_mann_whitney(
    df: pd.DataFrame,
    group_col: str,
    value_col: str,
) -> pd.DataFrame:
    """All-pairs Mann-Whitney with Holm-adjusted p-values."""
    groups = {
        str(name): _clean(g[value_col].tolist())
        for name, g in df.groupby(group_col, dropna=False)
    }
    rows: list[dict] = []
    for ga, gb in combinations(sorted(groups), 2):
        u, p = mann_whitney(groups[ga], groups[gb])
        rows.append({"group_a": ga, "group_b": gb, "u": u, "p_value": p})
    out = pd.DataFrame(rows)
    if not out.empty:
        out["p_holm"] = holm_correction(out["p_value"].tolist())
    return out
