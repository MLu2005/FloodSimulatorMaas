import math

import numpy as np
import pandas as pd

from flood_evac.analysis import stats


def test_mean_ci_basic():
    mean, lo, hi = stats.mean_ci([10.0, 20.0, 30.0])
    assert math.isclose(mean, 20.0)
    assert lo < mean < hi  # CI brackets the mean


def test_mean_ci_single_value_has_zero_width():
    mean, lo, hi = stats.mean_ci([42.0])
    assert mean == lo == hi == 42.0


def test_mean_ci_ignores_nan_and_none():
    mean, _, _ = stats.mean_ci([10.0, None, float("nan"), 30.0])
    assert math.isclose(mean, 20.0)


def test_summarize_groups_shape_and_n():
    df = pd.DataFrame({
        "routing": ["static", "static", "adaptive", "adaptive"],
        "clearance_time": [200.0, 210.0, 150.0, 160.0],
    })
    out = stats.summarize_groups(df, ["routing"], "clearance_time")
    assert set(out["routing"]) == {"static", "adaptive"}
    assert (out["n"] == 2).all()
    static_mean = out.loc[out["routing"] == "static", "mean"].iloc[0]
    assert math.isclose(static_mean, 205.0)


def test_summarize_groups_reports_cleared_fraction():
    # 2 of 4 runs censored (NaN clearance). mean must be over the 2 cleared,
    # and cleared_fraction must expose that only half cleared.
    df = pd.DataFrame({
        "routing": ["static"] * 4,
        "clearance_time": [200.0, 210.0, float("nan"), float("nan")],
    })
    out = stats.summarize_groups(df, ["routing"], "clearance_time")
    row = out.iloc[0]
    assert row["n"] == 2
    assert row["n_total"] == 4
    assert math.isclose(row["cleared_fraction"], 0.5)
    assert math.isclose(row["mean"], 205.0)


def test_mann_whitney_separated_groups_significant():
    u, p = stats.mann_whitney([1, 2, 3, 4, 5], [11, 12, 13, 14, 15])
    assert p < 0.05


def test_kruskal_three_groups_significant():
    h, p = stats.kruskal([1, 2, 3], [11, 12, 13], [21, 22, 23])
    assert p < 0.05


def test_holm_correction_known_values():
    adj = stats.holm_correction([0.01, 0.04, 0.03])
    assert [round(a, 4) for a in adj] == [0.03, 0.06, 0.06]


def test_pairwise_mann_whitney_columns():
    df = pd.DataFrame({
        "routing": ["a"] * 5 + ["b"] * 5,
        "clearance_time": [1, 2, 3, 4, 5, 11, 12, 13, 14, 15],
    })
    out = stats.pairwise_mann_whitney(df, "routing", "clearance_time")
    assert {"group_a", "group_b", "p_value", "p_holm"} <= set(out.columns)
    assert (out["p_holm"] <= 0.05).any()
