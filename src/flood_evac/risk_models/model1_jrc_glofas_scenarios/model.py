# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import json
from pathlib import Path

from flood_evac.risk_models.model1_jrc_glofas_scenarios.classification import (
    classify_edge_impacts,
    summarize_impacts,
)
from flood_evac.risk_models.model1_jrc_glofas_scenarios.config import Model1JrcGlofasConfig
from flood_evac.risk_models.model1_jrc_glofas_scenarios.sampling import sample_edge_depths
from flood_evac.risk_models.model1_jrc_glofas_scenarios.scenario_writer import write_jrc_glofas_scenarios


def run_model(cfg: Model1JrcGlofasConfig | None = None) -> dict[str, str]:
    """Build JRC/GloFAS edge-depth and road-impairment data products."""
    cfg = cfg or Model1JrcGlofasConfig()
    cfg.validate()

    edges_path = Path(cfg.edges_path)
    raster_paths = {rp: Path(cfg.raster_path_for(rp)) for rp in cfg.return_periods}
    out_dir = Path(cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    edge_depths = sample_edge_depths(
        edges_path=edges_path,
        raster_paths=raster_paths,
        network_crs=cfg.network_crs,
        sample_step_m=cfg.sample_step_m,
    )
    edge_impacts = classify_edge_impacts(edge_depths, closure_depth_m=cfg.closure_depth_m)
    summary = summarize_impacts(edge_impacts)

    depths_path = out_dir / "edge_depths_by_rp.parquet"
    impacts_path = out_dir / "edge_impacts_by_rp.parquet"
    summary_path = out_dir / "rp_impact_summary.csv"
    metadata_path = out_dir / "metadata.json"

    edge_depths.to_parquet(depths_path, index=False)
    edge_impacts.to_parquet(impacts_path, index=False)
    summary.to_csv(summary_path, index=False)

    metadata = {
        "model_name": cfg.model_name,
        "model_version": cfg.model_version,
        "config": cfg.to_dict(),
        "input_paths": {
            "edges": str(edges_path),
            "rasters": {rp: str(path) for rp, path in raster_paths.items()},
            "base_scenario": cfg.base_scenario_path,
        },
        "output_paths": {
            "edge_depths_by_rp": str(depths_path),
            "edge_impacts_by_rp": str(impacts_path),
            "rp_impact_summary": str(summary_path),
        },
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    scenario_outputs = write_jrc_glofas_scenarios(
        base_scenario_path=Path(cfg.base_scenario_path),
        edge_impacts_path=impacts_path,
        output_dir=Path(cfg.scenario_output_dir),
        return_periods=cfg.return_periods,
    )

    metadata["output_paths"]["scenarios"] = scenario_outputs
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    return {
        "edge_depths_by_rp": str(depths_path),
        "edge_impacts_by_rp": str(impacts_path),
        "rp_impact_summary": str(summary_path),
        "metadata": str(metadata_path),
        **{f"scenario_{name}": path for name, path in scenario_outputs.items()},
    }
