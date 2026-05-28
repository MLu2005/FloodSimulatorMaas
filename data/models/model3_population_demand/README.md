# Model 3 Population Demand

This directory contains the derived population-weighted Maastricht demand model
for whole-city counterfactual evacuation experiments.

It is not a historical claim that all Maastricht evacuated in July 2021. The
Randwyck/Heugem case remains the historical validation anchor.

## Source

- CBS Wijk- en Buurtkaart 2021 versie 3: https://www.cbs.nl/nl-nl/dossier/nederland-regionaal/geografische-data/wijk-en-buurtkaart-2021
- PDOK Atom feed: https://service.pdok.nl/cbs/wijkenbuurten/2021/atom/index.xml
- Cached source GeoPackage: `data/cache/cbs_wijkenbuurten_2021/wijkenbuurten_2021_v3.gpkg`

The source contains official CBS 2021 buurt geometries and key figures. The
builder uses `personenautos_totaal` as the preferred demand weight, then falls
back to households and population only if passenger cars are unavailable.

## Outputs

- `maastricht_population_origins_2021.csv`: one row per CBS buurt mapped to a road node.
- `maastricht_population_origins_2021.yaml`: scenario-ready weighted origin list.
- `maastricht_population_origin_nodes.parquet`: aggregated origin-node model input.
- `population_demand_audit.json`: machine-readable audit.
- `population_demand_audit.md`: human-readable audit.

## Current Model

- Weight variable: `personenautos_totaal`
- Total weight: `45650`
- Zones used: `44`
- Origin nodes: `43`
- Belgian residential origins: `no`

## Rebuild

```powershell
.\.venv\Scripts\python.exe .\scripts\build_population_demand.py --no-download
```
