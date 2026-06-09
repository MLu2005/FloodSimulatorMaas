# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml


def _load_base_scenario(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Base scenario is not a YAML mapping: {path}")
    return data


def _flood_events_for_rp(edge_impacts: pd.DataFrame, rp: str) -> list[dict[str, object]]:
    rp_edges = edge_impacts[(edge_impacts["rp"] == rp) & (edge_impacts["max_depth_m"] > 0.0)].copy()
    rp_edges = rp_edges.sort_values("edge_id")
    return [
        {
            "edge_id": int(row.edge_id),
            "tick": 0,
            "impact": "flood",
            "factor": 0.0,
            "depth_m": round(float(row.max_depth_m), 3),
        }
        for row in rp_edges.itertuples(index=False)
    ]


def _scenario_name(rp: str) -> str:
    return f"maastricht_jrc_glofas_{rp}.yaml"


def write_jrc_glofas_scenarios(
    *,
    base_scenario_path: Path,
    edge_impacts_path: Path,
    output_dir: Path,
    return_periods: tuple[str, ...],
) -> dict[str, str]:
    """Write runnable simulation YAMLs for baseline and each JRC/GloFAS RP.

    The generated RP scenarios keep all non-hazard settings from the base
    scenario and replace the hazard block with explicit ``impact: flood``
    events at tick 0. The runtime simulator then applies the same depth rule
    mirrored by the Model 1 classifier.
    """
    base = _load_base_scenario(base_scenario_path)
    edge_impacts = pd.read_parquet(edge_impacts_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    outputs: dict[str, str] = {}

    baseline = dict(base)
    baseline["hazard"] = {"events": [], "stochastic": None}
    baseline_path = output_dir / "maastricht_jrc_glofas_baseline.yaml"
    baseline_path.write_text(yaml.safe_dump(baseline, sort_keys=False), encoding="utf-8")
    outputs["baseline"] = str(baseline_path)

    for rp in return_periods:
        scenario = dict(base)
        scenario["hazard"] = {
            "events": _flood_events_for_rp(edge_impacts, rp),
            "stochastic": None,
        }
        path = output_dir / _scenario_name(rp)
        path.write_text(yaml.safe_dump(scenario, sort_keys=False), encoding="utf-8")
        outputs[rp] = str(path)

    return outputs
