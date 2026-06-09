# Author: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Model1JrcGlofasConfig:
    """Configuration for JRC/GloFAS road-depth scenario products."""

    model_name: str = "model1_jrc_glofas_scenarios"
    model_version: str = "1.0.0"

    edges_path: str = "data/core/edges.parquet"
    raster_dir: str = "data/reference/jrc_glofas/tiles"
    raster_tile_prefix: str = "ID113_N60_W0"
    output_dir: str = "data/models/model1_jrc_glofas_scenarios"
    base_scenario_path: str = "scenarios/maastricht_city_population_weighted.yaml"
    scenario_output_dir: str = "scenarios/01_hazard_severity"

    network_crs: str = "EPSG:32631"
    sample_step_m: float = 10.0
    closure_depth_m: float = 0.30
    return_periods: tuple[str, ...] = ("RP10", "RP20", "RP50", "RP75", "RP100", "RP200", "RP500")

    def raster_path_for(self, rp: str) -> str:
        return f"{self.raster_dir}/{self.raster_tile_prefix}_{rp}_depth.tif"

    def to_dict(self) -> dict:
        return asdict(self)

    def validate(self) -> None:
        if self.sample_step_m <= 0:
            raise ValueError("sample_step_m must be > 0")
        if self.closure_depth_m <= 0:
            raise ValueError("closure_depth_m must be > 0")
        if not self.return_periods:
            raise ValueError("return_periods must not be empty")
