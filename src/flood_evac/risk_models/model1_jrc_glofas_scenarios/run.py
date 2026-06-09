# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import argparse

from flood_evac.risk_models.model1_jrc_glofas_scenarios.config import Model1JrcGlofasConfig
from flood_evac.risk_models.model1_jrc_glofas_scenarios.model import run_model


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Model 1 JRC/GloFAS RP road-depth and impairment data products.")
    parser.add_argument("--edges-path", default=Model1JrcGlofasConfig.edges_path)
    parser.add_argument("--raster-dir", default=Model1JrcGlofasConfig.raster_dir)
    parser.add_argument("--raster-tile-prefix", default=Model1JrcGlofasConfig.raster_tile_prefix)
    parser.add_argument("--output-dir", default=Model1JrcGlofasConfig.output_dir)
    parser.add_argument("--base-scenario-path", default=Model1JrcGlofasConfig.base_scenario_path)
    parser.add_argument("--scenario-output-dir", default=Model1JrcGlofasConfig.scenario_output_dir)
    parser.add_argument("--network-crs", default=Model1JrcGlofasConfig.network_crs)
    parser.add_argument("--sample-step-m", type=float, default=Model1JrcGlofasConfig.sample_step_m)
    parser.add_argument("--closure-depth-m", type=float, default=Model1JrcGlofasConfig.closure_depth_m)
    parser.add_argument(
        "--return-periods",
        default=",".join(Model1JrcGlofasConfig.return_periods),
        help="Comma-separated return periods, e.g. RP10,RP20,RP50",
    )
    args = parser.parse_args()

    cfg = Model1JrcGlofasConfig(
        edges_path=args.edges_path,
        raster_dir=args.raster_dir,
        raster_tile_prefix=args.raster_tile_prefix,
        output_dir=args.output_dir,
        base_scenario_path=args.base_scenario_path,
        scenario_output_dir=args.scenario_output_dir,
        network_crs=args.network_crs,
        sample_step_m=args.sample_step_m,
        closure_depth_m=args.closure_depth_m,
        return_periods=tuple(rp.strip() for rp in args.return_periods.split(",") if rp.strip()),
    )
    outputs = run_model(cfg)
    for name, path in outputs.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
