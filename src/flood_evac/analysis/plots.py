"""Shared matplotlib style and CI plot primitives for report figures.

All functions take a *summary* DataFrame (output of stats.summarize_groups:
columns mean, ci_lo, ci_hi) so error bars are real 95% CIs, not std.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

_PALETTE = ["#4C72B0", "#DD8452", "#55A868", "#C44E52", "#8172B3"]


# writer: Omar
def set_style() -> None:
    """Apply a consistent, print-friendly style. Call once before plotting."""
    plt.rcParams.update({
        "figure.dpi": 120,
        "savefig.dpi": 150,
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.3,
        "axes.axisbelow": True,
    })


# writer: Omar
def _yerr(summary):
    means = summary["mean"].to_numpy(dtype=float)
    lo = summary["ci_lo"].to_numpy(dtype=float)
    hi = summary["ci_hi"].to_numpy(dtype=float)
    return np.vstack([means - lo, hi - means])


# writer: Omar
def bar_with_ci(summary, x: str, ylabel: str = "mean", ax=None):
    """Bar chart with 95% CI whiskers. summary from stats.summarize_groups."""
    if ax is None:
        fig, ax = plt.subplots(figsize=(6, 4))
    else:
        fig = ax.figure
    labels = summary[x].astype(str).tolist()
    ax.bar(labels, summary["mean"].to_numpy(dtype=float),
           yerr=_yerr(summary), capsize=4, color=_PALETTE[0])
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel)
    fig.tight_layout()
    return fig


# writer: Omar
def line_with_ci(summary, x: str, hue: str, ylabel: str = "mean", ax=None):
    """One CI line per hue level (e.g. routing) across an ordered x (e.g. compliance)."""
    if ax is None:
        fig, ax = plt.subplots(figsize=(6, 4))
    else:
        fig = ax.figure
    for i, (level, g) in enumerate(summary.groupby(hue)):
        g = g.sort_values(x)
        xs = g[x].to_numpy(dtype=float)
        means = g["mean"].to_numpy(dtype=float)
        ax.plot(xs, means, marker="o", label=str(level), color=_PALETTE[i % len(_PALETTE)])
        ax.fill_between(xs, g["ci_lo"].to_numpy(dtype=float),
                        g["ci_hi"].to_numpy(dtype=float), alpha=0.2,
                        color=_PALETTE[i % len(_PALETTE)])
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel)
    ax.legend(title=hue)
    fig.tight_layout()
    return fig


# writer: Omar
def box_plot(df, x: str, y: str, ylabel: str | None = None, ax=None):
    """Box plot of raw values grouped by x. df is the raw (non-summarized) DataFrame."""
    if ax is None:
        fig, ax = plt.subplots(figsize=(6, 4))
    else:
        fig = ax.figure
    groups = df.groupby(x, sort=True)[y].apply(lambda s: s.dropna().tolist())
    labels = list(groups.index.astype(str))
    data = [groups[lbl] for lbl in labels]
    bp = ax.boxplot(data, tick_labels=labels, patch_artist=True)
    for patch in bp["boxes"]:
        patch.set_facecolor(_PALETTE[0])
        patch.set_alpha(0.6)
    ax.set_xlabel(x)
    ax.set_ylabel(ylabel or y)
    fig.tight_layout()
    return fig


# writer: Omar
def save_fig(fig, path: Path | str) -> Path:
    """Save as both PDF (for LaTeX) and PNG (for slides). Returns the PDF path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = path.with_suffix(".pdf")
    fig.savefig(pdf, bbox_inches="tight")
    fig.savefig(path.with_suffix(".png"), bbox_inches="tight")
    plt.close(fig)
    return pdf
