# LIWO / Basisinformatie Overstromingen Reference Data

This folder contains clipped LIWO maximum flood-depth GeoTIFFs for the
Maastricht study area.

Source:

- Public viewer/API: `https://basisinformatie-overstromingen.nl/`
- LIWO API layer set: `Maximale overstromingsdiepte Nederland` (`id=1`)
- GeoServer WCS endpoint: `https://basisinformatie-overstromingen.nl/geoserver/ows`
- Namespace: `LIWO_Basis`
- CRS: `EPSG:28992`
- Native resolution: 5 m
- Source metadata date reported by LIWO: `2025-04-04`

Downloaded AOI bounds in `EPSG:28992`:

- minx: `171177.0348712511`
- miny: `311526.5561051485`
- maxx: `179605.9392538722`
- maxy: `322741.9496954273`

Files in `tiles/`:

- `MaximaleWaterdiepteNederland_Kaart1_maastricht_28992.tif`: grote kans, approximately once in 10 years.
- `MaximaleWaterdiepteNederland_Kaart2_maastricht_28992.tif`: middelgrote kans, approximately once in 100 years.
- `MaximaleWaterdiepteNederland_Kaart3_maastricht_28992.tif`: kleine kans, approximately once in 1,000 years.
- `MaximaleWaterdiepteNederland_Kaart4_maastricht_28992.tif`: zeer kleine kans, approximately once in 10,000 years.
- `MaximaleWaterdiepteNederland_Kaart5_maastricht_28992.tif`: extreem kleine kans, approximately once in 100,000 years or more extreme.

These rasters are composite maximum-depth maps. LIWO notes that possible
floods shown in the composite maps do not all occur simultaneously.
