# Active Pipeline

This file maps the active code hierarchy under `src/flood_evac`.

## Main Data Rebuild

Use these scripts for the normal network/data rebuild path:

- `detect_road_water_crossings.py`
- `detect_topological_intersections.py`
- `sync_authoritative_core.py`
- `rebuild_clean_final_core.py`
- `qa_check_data_consistency.py`
- `rebuild_all_data.py`

Authoritative data:

- `data/core`
- `data/layers`

Convenience / QA views:

- `data/core/nodes_clean.parquet`
- `data/core/edges_clean.parquet`

## Elevation Hierarchy

`elevation/` is the main elevation implementation for the final project pipeline.
It builds the merged Dutch AHN + Belgian DTM/MNT elevation layer and samples it
onto the road graph.

Run it with:

```powershell
python -m flood_evac.elevation.pipeline
```

Expected final elevation outputs:

- `data/dtm/terrain_merged/output/nodes_with_terrain_merged.parquet`
- `data/dtm/terrain_merged/output/edges_with_terrain_merged.parquet`
- `data/dtm/terrain_merged/output/validation_report.json`

Belgian source folders:

- `data/dtm/belgium/raw/`
- `data/dtm/belgium/index/`
- `data/dtm/belgium/tiles/`
- `data/dtm/belgium/output/`

`elevation/ahn4/` contains the Dutch AHN4 source implementation used by the
merged elevation pipeline. There is no separate top-level AHN4 implementation;
AHN4 now lives under the elevation hierarchy.

AHN4-only compatibility runner:

```powershell
python -m flood_evac.elevation.ahn4.pipeline
```

AHN4-only outputs:

- `data/dtm/ahn4/index/`
- `data/dtm/ahn4/tiles/`
- `data/dtm/ahn4/output/nodes_with_ahn.parquet`
- `data/dtm/ahn4/output/edges_with_ahn.parquet`

## Risk Model Hierarchy

`risk_models/` contains the three scientific flood-risk model stages:

- `model1_static_susceptibility/`: terrain-based static susceptibility.
- `model2_scenario_network_impact/`: scenario-aware graph/network disruption.
- `model3_validation_benchmark/`: external validation/benchmarking against reference flood labels.
- `base/`: shared utilities used by all risk models.

Model 1 prefers merged terrain outputs first, then AHN4-only outputs, then the
core graph as a last fallback.

## Runtime Simulation

The evacuation simulation engine is separate from the elevation/risk-model build
pipeline:

- `config/`
- `network/`
- `demand/`
- `hazard/`
- `routing/`
- `engine/`
- `experiment/`
- `output/`
- `models/`

## Legacy / Cleanup Notes

Generated cache folders such as `__pycache__`, `.pytest_cache`, and
`pytest-cache-files-*` are not source code and can be deleted.

Scripts moved to `maintenance_legacy` are not part of the normal day-to-day
rebuild path.
