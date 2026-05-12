from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RiskScore:
    edge_id: int
    score: float
    risk_class: str


@dataclass(frozen=True)
class RiskResult:
    model_name: str
    num_edges: int
    output_path: str

