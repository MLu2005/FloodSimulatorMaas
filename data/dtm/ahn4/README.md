# AHN4 Elevation Inputs and Outputs

This folder is used by the Dutch AHN4 elevation pipeline.

The AHN4 rasters are not stored in the repository by default. They are fetched
from the PDOK AHN4 DTM catalog when the AHN4-only or merged elevation pipeline
runs.

Expected generated layout:

- `index/`: downloaded/parsing metadata for the PDOK AHN4 DTM catalog.
- `tiles/`: downloaded AHN4 DTM raster tiles selected for the graph AOI.
- `output/`: AHN4-only graph elevation outputs.

Main command:

```powershell
python -m flood_evac.elevation.ahn4.pipeline
```

The merged AHN + Belgium elevation pipeline also uses this folder for Dutch AHN
source data:

```powershell
python -m flood_evac.elevation.pipeline
```

Expected AHN4-only outputs:

- `data/dtm/ahn4/output/nodes_with_ahn.parquet`
- `data/dtm/ahn4/output/edges_with_ahn.parquet`
- `data/dtm/ahn4/output/validation_report.json`

