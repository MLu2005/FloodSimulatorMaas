from __future__ import annotations

from flood_evac.risk_models.base.io import read_edges, write_scores
from flood_evac.risk_models.base.types import RiskResult
from flood_evac.risk_models.model2_placeholder.config import Model2Config
from flood_evac.risk_models.model2_placeholder.features import build_features
from flood_evac.risk_models.model2_placeholder.scoring import score_edges


def run_model(cfg: Model2Config | None = None) -> RiskResult:
    cfg = cfg or Model2Config()
    edges = read_edges(cfg.edges_path)
    features = build_features(edges)
    scored = score_edges(features)
    out = scored[["edge_id", "risk_score", "risk_class"]].copy()
    out_path = write_scores(out, cfg.out_path)
    return RiskResult("model2_placeholder", int(len(out)), str(out_path))

