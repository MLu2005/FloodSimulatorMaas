# Belgian Raw Elevation Inputs

Place official Belgian terrain/elevation-model rasters here.

Supported layout:

- `data/dtm/belgium/raw/flanders/*.tif` for DHMV II DTM (Flanders/Brussels)
- `data/dtm/belgium/raw/wallonia/*.tif` for Wallonia MNT 2021-2022

The merged elevation pipeline scans these folders recursively and selects only rasters
intersecting the graph AOI.

Automatic download:
- The pipeline can fetch official Flanders DHMV II DTM 1m chunks for the AOI
  through the official WCS endpoint.
- Wallonia remains supported via local files or explicit manifest URLs.
