# Model 1: JRC/GloFAS Road Impact Scenarios

This model converts JRC/GloFAS European river-flood depth rasters into
road-level impact data products for the Maastricht evacuation network.

Inputs:

- `data/core/edges.parquet`
- `data/reference/jrc_glofas/tiles/ID113_N60_W0_RP*_depth.tif`

Method:

1. Sample points every 10 meters along each road edge.
2. Reproject those points from the road-network CRS (`EPSG:32631`) into the
   raster CRS.
3. Read flood depth at each point from each return-period raster.
4. Assign each road edge the maximum sampled depth for that return period.
5. Classify the road impact:
   - `open`: depth <= 0 m
   - `speed_constrained`: 0 < depth < 0.30 m
   - `closed`: depth >= 0.30 m

Outputs:

- `edge_depths_by_rp.parquet`
- `edge_impacts_by_rp.parquet`
- `rp_impact_summary.csv`
- `metadata.json`
- `scenarios/01_hazard_severity/maastricht_jrc_glofas_baseline.yaml`
- `scenarios/01_hazard_severity/maastricht_jrc_glofas_RP*.yaml`

Generated simulation scenarios use `impact: flood` with the sampled `depth_m`,
letting the simulation engine apply its existing depth-to-speed and closure
logic. Existing `hazard_s*.yaml` files remain stochastic hazard scenarios; the
`maastricht_jrc_glofas_*` files are deterministic return-period scenarios.
