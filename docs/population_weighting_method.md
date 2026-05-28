# Population Weighting Method

This document describes the population-weighted Maastricht demand model used for
whole-city counterfactual evacuation experiments.

The July 2021 Randwyck/Heugem case remains the historical validation anchor.
The population-weighted city scenario is not a claim that all Maastricht
evacuated during July 2021. It is a more realistic demand base for research
questions that intentionally test Maastricht-wide counterfactual disruption,
routing, intervention, and behavior assumptions.

## Source Data

Primary source:

- CBS Wijk- en Buurtkaart 2021 versie 3:
  <https://www.cbs.nl/nl-nl/dossier/nederland-regionaal/geografische-data/wijk-en-buurtkaart-2021>
- PDOK Atom download feed:
  <https://service.pdok.nl/cbs/wijkenbuurten/2021/atom/index.xml>

The builder uses the PDOK GeoPackage:

```text
data/cache/cbs_wijkenbuurten_2021/wijkenbuurten_2021_v3.gpkg
```

The cache file is a source cache, not the core derived model output. The
derived model lives under:

```text
data/models/model3_population_demand/
```

## Weight Variable

The model uses the following priority:

1. `personenautos_totaal`
2. `aantal_huishoudens`
3. `aantal_inwoners`

For the current Maastricht 2021 build, passenger cars were available for every
used CBS buurt, so the final weight variable is:

```text
personenautos_totaal
```

This is more appropriate than raw population because each simulator agent is a
vehicle-like evacuation unit.

## Zone Selection

The pipeline keeps only:

- CBS buurten where `gemeentenaam == Maastricht`,
- non-water zones,
- zones with positive demand weight.

Belgian residential origins are not generated. Belgian-side graph nodes can
still be used as outbound boundary exits where they are plausible, but not as
residential demand origins.

## Mapping Zones To Graph Nodes

Each CBS buurt is mapped to one valid road-network origin node:

1. Reproject CBS buurt geometry to the graph CRS, `EPSG:32631`.
2. Filter candidate road nodes to nodes inside the Maastricht municipality
   union and not in the configured exit-node list.
3. For each buurt, prefer candidate nodes inside that buurt polygon.
4. Rank inside-zone nodes by major-intersection flag, intersection flag,
   graph degree, and distance to the zone representative point.
5. If a buurt has no road-network node inside its polygon, map it to the
   nearest Maastricht candidate node and flag it in the audit.

Current audit result:

```text
44 CBS zones used
43 unique origin nodes
45,650 total passenger-car weight
2 zones fallback-mapped outside their own polygon
0 unreachable origin nodes
0 Belgian residential origins
```

The two fallback-mapped zones are:

```text
BU09350502 Itteren
BU09350503 Meerssenhoven
```

Together they represent 550 passenger-car weight, about 1.2 percent of the
modelled demand weight. This is a graph-coverage limitation: the current core
road graph does not provide a valid candidate node inside those CBS polygons.

## Output Files

```text
data/models/model3_population_demand/maastricht_population_origins_2021.csv
data/models/model3_population_demand/maastricht_population_origins_2021.yaml
data/models/model3_population_demand/maastricht_population_origin_nodes.parquet
data/models/model3_population_demand/population_demand_audit.json
data/models/model3_population_demand/population_demand_audit.md
data/models/model3_population_demand/README.md
```

The scenario generated from this model is:

```text
scenarios/maastricht_city_population_weighted.yaml
```

## Equal-Weight Comparison

The old city smoke scenario has 34 equal-weight origin nodes. Its dominant
nearest-exit share is 0.412.

The population-weighted scenario has 43 weighted origin nodes. Its dominant
weighted nearest-exit share is 0.484.

Interpretation: the population-weighted model changes the demand distribution
without collapsing the whole city into one exit. It is therefore a better base
for final whole-city RQ experiments than the equal-weight smoke scenario.

## Rebuild Command

After the CBS GeoPackage is cached:

```powershell
.\.venv\Scripts\python.exe .\scripts\build_population_demand.py --no-download
```

If the cache is missing, omit `--no-download` and the script will download the
PDOK GeoPackage.

## Post-Processing Existing Runs

The current RQ pilot raw run folders contain `agents.csv`. They can be
post-processed without rerunning simulations:

```powershell
.\.venv\Scripts\python.exe .\scripts\postprocess_agent_outcomes.py --results-dir .\results\research_question_suite
```

This writes:

```text
results/research_question_suite/origin_outcomes_all.csv
results/research_question_suite/behavior_outcomes_all.csv
results/research_question_suite/zone_outcomes_all.csv
```

Per-run `origin_outcomes.csv`, `behavior_outcomes.csv`, and where possible
`zone_outcomes.csv` are also written into run folders.

## Smoke Comparison

A small local smoke suite compares equal-weight and population-weighted demand:

```powershell
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m flood_evac --experiment .\experiments\maastricht_population_demand_smoke.yaml --results-dir .\results\population_demand_smoke --workers 1 --force-rerun
.\.venv\Scripts\python.exe .\scripts\summarize_rq_suite.py --results-dir .\results\population_demand_smoke --output-dir .\results\population_demand_smoke --experiment-id population_demand_smoke
.\.venv\Scripts\python.exe .\scripts\postprocess_agent_outcomes.py --results-dir .\results\population_demand_smoke
```

The current smoke result is documented in:

```text
docs/population_demand_smoke_result.md
```

## Validation Framing

This improves realism in the demand layer. It does not validate individual
routes and it does not make the city-wide scenario a historical reconstruction.

The correct claim is:

> Whole-city counterfactual experiments now sample Maastricht origins according
> to official CBS 2021 passenger-car distribution instead of equal-weight
> representative nodes.
