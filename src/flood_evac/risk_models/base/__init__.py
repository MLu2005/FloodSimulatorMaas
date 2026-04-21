"""Shared primitives for risk models."""

from flood_evac.risk_models.base.classification import classify_score
from flood_evac.risk_models.base.diagnostics import summarize_scores
from flood_evac.risk_models.base.io import read_edges, read_nodes, write_scores
from flood_evac.risk_models.base.metadata import build_run_metadata
from flood_evac.risk_models.base.spatial import safe_normalize
from flood_evac.risk_models.base.types import RiskResult, RiskScore

__all__ = [
    "RiskResult",
    "RiskScore",
    "classify_score",
    "summarize_scores",
    "read_edges",
    "read_nodes",
    "write_scores",
    "build_run_metadata",
    "safe_normalize",
]

