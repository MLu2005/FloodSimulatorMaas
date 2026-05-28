# Population Demand Audit

Model: `model3_population_demand`

Source: CBS Wijk- en Buurtkaart 2021 versie 3 via PDOK Atom GeoPackage.

## Summary

- Total demand weight: `45650`
- Weight variable: `personenautos_totaal`
- CBS zones used: `44`
- Origin nodes: `43`
- Zones not mapped to a node inside their own polygon: `2`
- Fallback-mapped weight share: `0.012`
- Belgian residential origins: `no`

## Top Weighted Zones

| Zone code | Zone name | Weight | Selected node |
|---|---|---:|---:|
| BU09350602 | Heer | 3025 | 41958897 |
| BU09350406 | Amby | 2935 | 41992413 |
| BU09350209 | Daalhof | 2860 | 41962212 |
| BU09350603 | De Heeg | 2675 | 41942427 |
| BU09350405 | Scharn | 2650 | 41975219 |
| BU09350207 | Malberg | 2205 | 41992654 |
| BU09350006 | Wyck | 1780 | 41971093 |
| BU09350601 | Heugem | 1760 | 41943189 |
| BU09350402 | Wittevrouwenveld | 1660 | 41983012 |
| BU09350100 | Villapark | 1530 | 7161142885 |

## Top Weighted Origin Nodes

| Node | Weight | Zone count | Zones |
|---:|---:|---:|---|
| 41958897 | 3025 | 1 | Heer |
| 41992413 | 2935 | 1 | Amby |
| 41962212 | 2860 | 1 | Daalhof |
| 41942427 | 2675 | 1 | De Heeg |
| 41975219 | 2650 | 1 | Scharn |
| 41992654 | 2205 | 1 | Malberg |
| 41971093 | 1780 | 1 | Wyck |
| 41943189 | 1760 | 1 | Heugem |
| 41983012 | 1660 | 1 | Wittevrouwenveld |
| 7161142885 | 1530 | 1 | Villapark |

## Nearest Exit Distribution

Population-weighted closest-exit weights:

```json
{
  "3786532112": 770.0,
  "41955448": 3275.0,
  "295642918": 22095.0,
  "11708354873": 0.0,
  "454640259": 855.0,
  "361147525": 0.0,
  "94101886": 15980.0,
  "1435417215": 0.0,
  "41929896": 2675.0
}
```

Dominant weighted exit share: `0.484`

Unreachable origin nodes: `0`

## Equal-Weight City Comparison

- Equal-weight origin nodes: `34`
- Equal-weight total weight: `34`
- Equal-weight dominant exit share: `0.412`
- Population-weighted origin nodes: `43`
- Population-weighted total weight: `45650`
- Population-weighted dominant exit share: `0.484`

Interpretation: the old city scenario is a spatial smoke test. This model is the
preferred whole-city counterfactual demand input because it weights Maastricht
origins by official 2021 passenger-car counts where available.
