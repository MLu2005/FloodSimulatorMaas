# Population Demand Audit

Model: `model3_population_demand`

Source: CBS Wijk- en Buurtkaart 2021 versie 3 via PDOK Atom GeoPackage.

## Summary

- Total demand weight: `45650`
- Weight variable: `personenautos_totaal`
- Max nodes per zone: `8`
- CBS zones used: `44`
- CBS-to-node allocation rows: `352`
- Origin nodes: `343`
- Zones not mapped to a node inside their own polygon: `2`
- Fallback-mapped weight share: `0.012`
- Belgian residential origins: `no`

## Top Weighted Zones

| Zone code | Zone name | Weight | Node count | Selected nodes |
|---|---|---:|---:|---|
| BU09350602 | Heer | 3025 | 8 | 41957515;41956843;41956680;41958897;41958907;41957752;41957120;41958018 |
| BU09350406 | Amby | 2935 | 8 | 41991736;31092488;41990308;41992414;41995532;41995846;41992413;41991417 |
| BU09350209 | Daalhof | 2860 | 8 | 41961361;41961034;41961832;41959991;41959839;41962184;41960682;41960402 |
| BU09350603 | De Heeg | 2675 | 8 | 41942179;41942757;41941949;41942884;41942427;41942060;41941588;41941957 |
| BU09350405 | Scharn | 2650 | 8 | 41971660;41970542;41971449;41970889;41970643;41971459;41971282;41969496 |
| BU09350207 | Malberg | 2205 | 8 | 41994422;41994739;41993575;11618461356;41993230;41995223;41993909;41992959 |
| BU09350006 | Wyck | 1780 | 8 | 359969685;183957959;294792090;41970914;41970925;41971005;41971007;295350062 |
| BU09350601 | Heugem | 1760 | 8 | 41941331;6416822617;41940424;41940140;41942206;41942193;6416822616;1700814739 |
| BU09350402 | Wittevrouwenveld | 1660 | 8 | 6060908750;6060908748;6060908751;41984130;3110921082;41984201;3118450737;41982319 |
| BU09350100 | Villapark | 1530 | 8 | 41954676;41955188;1851238989;41955193;7161142885;41955354;41955242;41955389 |

## Top Weighted Origin Nodes

| Node | Weight | Zone count | Zones |
|---:|---:|---:|---|
| 41991736 | 413 | 1 | Amby |
| 31092488 | 402 | 1 | Amby |
| 41957515 | 389 | 1 | Heer |
| 41990308 | 384 | 1 | Amby |
| 41956843 | 381 | 1 | Heer |
| 41956680 | 380 | 1 | Heer |
| 41958897 | 378 | 1 | Heer |
| 41958907 | 377 | 1 | Heer |
| 41957752 | 377 | 1 | Heer |
| 41957120 | 373 | 1 | Heer |

## Nearest Exit Distribution

Population-weighted closest-exit weights:

```json
{
  "3786532112": 790.0,
  "41955448": 3947.27,
  "295642918": 22627.388,
  "11708354873": 0.0,
  "454640259": 1255.28,
  "361147525": 0.0,
  "94101886": 15027.332,
  "1435417215": 0.0,
  "41929896": 2002.73
}
```

Dominant weighted exit share: `0.496`

Unreachable origin nodes: `0`

## Equal-Weight City Comparison

- Equal-weight generated origin nodes: `343`
- Equal-weight total weight: `343`
- Equal-weight dominant exit share: `0.452`
- Population-weighted origin nodes: `343`
- Population-weighted total weight: `45650`
- Population-weighted dominant exit share: `0.496`

Interpretation: this model keeps the official Maastricht passenger-car weights
but spreads each buurt across multiple road-network origin nodes instead of
collapsing every buurt to one node. Fallback zones without internal graph nodes
are split uniformly across their nearest reachable candidates.
