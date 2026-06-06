# RQ2 Zone Risk Results

## Research question

Which origin zones (CBS buurten) show the highest mean evacuation time and
trapped-agent rate under a severe stochastic flood, and how spatially
concentrated is that risk across the network?

## Experiment

- Routing strategy: adaptive
- Flood: severe stochastic, severity 0.25
- Maximum flood events per run: 160
- Runs: 20 independent seeds (0-19)
- Agents: 3,000 per run
- Total simulated agent records: 60,000
- CBS buurten represented: 44

## Highest trapped-agent rates

| Rank | CBS buurt | Mean trapped rate | Mean evacuation time |
|---:|---|---:|---:|
| 1 | Itteren | 25.83% | 854.1 s |
| 2 | Borgharen | 12.72% | 825.2 s |
| 3 | Boschpoort | 11.81% | 394.0 s |
| 4 | Meerssenhoven | 9.41% | 682.6 s |

Only these four buurten recorded trapped agents. Across all runs, 429 agents
were trapped, with an average of 21.45 trapped agents per run.

## Highest mean evacuation times

| Rank | CBS buurt | Mean evacuation time | Mean trapped rate |
|---:|---|---:|---:|
| 1 | Oud-Caberg | 2,123.9 s | 0.00% |
| 2 | Dousberg-Hazendans | 2,062.3 s | 0.00% |
| 3 | Campagne | 2,026.7 s | 0.00% |
| 4 | Daalhof | 2,016.3 s | 0.00% |
| 5 | Wolder | 1,938.2 s | 0.00% |

## Spatial concentration

| Metric | Top-5 share | Gini |
|---|---:|---:|
| Trapped-agent burden | 1.000 | 0.938 |
| Mean evacuation time | 0.239 | 0.379 |

The trapped-agent burden is extremely concentrated. The top five share is
100%, and the Gini coefficient is 0.938. In practice, all trapped outcomes
occurred in four northern buurten. Mean evacuation time is less concentrated:
the five slowest buurten account for 23.9% of the sum of zone mean travel
times, with a Gini coefficient of 0.379.

## Interpretation

The two risk dimensions have different spatial patterns. Immediate failure
risk is concentrated in northern flood-adjacent buurten, especially Itteren
and Borgharen. Long evacuation times are concentrated in western Maastricht,
where agents generally still evacuate successfully. This means a single
city-wide risk score would hide two operationally distinct problems:

1. Northern zones need measures that reduce trapping and preserve viable exit
   routes during flooding.
2. Western zones need measures that reduce long travel and congestion delays.

## Data notes

- The buurt mapping preserves the complete trapped-agent total: 429 trapped
  agents in the raw run index and 429 after zone allocation.
- The mapping also preserves all 60,000 simulated agent records exactly.
- All four trapped-risk zones and the leading travel-time zones contain agents
  in all 20 seeds.
- A few very small buurten contain no sampled agents in some seeds, so their
  effective run count is 14 or 16 rather than 20.
- No run reached full network clearance within the configured simulation
  horizon. Mean travel time is therefore calculated from agents with observed
  evacuation travel times, while trapped rate includes all agents assigned to
  the zone.
- Across the 20 runs, 113 agents remained in transit at the simulation horizon
  (between 1 and 10 per run). They are included in zone population counts but
  do not have an observed travel time.

## Robustness checks

- Itteren had the highest trapped rate in 17 of the 20 seeds. Boschpoort ranked
  first in two seeds and Borgharen in one.
- Itteren's mean trapped rate was 25.83%, with an approximate 95% confidence
  interval of 21.86%-29.79%. This does not overlap the corresponding interval
  for Borgharen (9.81%-15.63%), supporting Itteren as the consistently
  highest-risk buurt.
- Oud-Caberg had the highest mean travel time in 10 seeds. Wolder ranked first
  in four, while Campagne ranked first in two. The confidence intervals for
  the slowest western buurten overlap, so the western high-delay cluster is
  more reliable than the exact ordering within that cluster.
- Zone mean travel time is positively associated with free-flow network time
  to the nearest exit (Spearman rho = 0.587, p < 0.001). This supports the
  interpretation that the western travel-time pattern reflects network
  remoteness as well as simulated congestion and rerouting.

## Interpretation limits

- Mean travel time is conditional on successful evacuation. It should be
  described as "mean travel time among evacuated agents," not as a complete
  measure of outcome severity.
- The trapped-agent top-5 share and Gini measure concentration of the absolute
  trapped burden. The travel-time concentration calculation compares zone mean
  travel times and is not population-weighted.
- `exposure_ticks` is almost zero in this experiment because it records time
  physically spent on closed or flood-affected edges. It is not a general
  measure of residential flood exposure and should not be used as a central
  RQ2 result.
