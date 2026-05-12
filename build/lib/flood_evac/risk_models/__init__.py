"""Modular flood-risk model package.

This package is intentionally isolated from the existing simulation runtime.
Nothing here is auto-wired into the engine until explicitly integrated.
"""

from flood_evac.risk_models.base.types import RiskResult, RiskScore

__all__ = ["RiskResult", "RiskScore"]

