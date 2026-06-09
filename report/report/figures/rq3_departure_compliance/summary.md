# RQ3 River-Adjacent Analysis

Unique river-adjacent runs analyzed: **600**.

## Source Files
- index.csv: 600 raw rows

## Seed Coverage
- severity15 / normal / compliance 1.0: 50 seeds, 8 missing clearance values
- severity15 / uniform / compliance 1.0: 50 seeds, 4 missing clearance values
- severity15 / normal / compliance 0.7: 50 seeds, 11 missing clearance values
- severity15 / uniform / compliance 0.7: 50 seeds, 7 missing clearance values
- severity15 / normal / compliance 0.4: 50 seeds, 17 missing clearance values
- severity15 / uniform / compliance 0.4: 50 seeds, 3 missing clearance values
- severity25 / normal / compliance 1.0: 50 seeds, 5 missing clearance values
- severity25 / uniform / compliance 1.0: 50 seeds, 1 missing clearance values
- severity25 / normal / compliance 0.7: 50 seeds, 6 missing clearance values
- severity25 / uniform / compliance 0.7: 50 seeds, 4 missing clearance values
- severity25 / normal / compliance 0.4: 50 seeds, 5 missing clearance values
- severity25 / uniform / compliance 0.4: 50 seeds, 5 missing clearance values

## Highest-Level Findings
- Lowest mean trapped count: severity15 / uniform / compliance 1.0 (97.8).
- Highest mean trapped count: severity15 / normal / compliance 0.7 (297.7).
- Fastest mean clearance among cleared runs: severity15 / normal / compliance 0.7 (2352.1 ticks).

## Largest Paired Effects On Trapped Agents
- distribution_effect (severity15, all, 0.4): normal - uniform = 198.04, p=0.0000, n=50
- distribution_effect (severity15, all, 1.0): normal - uniform = 197.30, p=0.0000, n=50
- distribution_effect (severity15, all, 0.7): normal - uniform = 195.86, p=0.0000, n=50
- severity_effect (all, normal, 0.7): severity25 - severity15 = -129.08, p=0.0000, n=50
- severity_effect (all, normal, 1.0): severity25 - severity15 = -125.20, p=0.0000, n=50
- severity_effect (all, normal, 0.4): severity25 - severity15 = -124.28, p=0.0000, n=50
- distribution_effect (severity25, all, 0.4): normal - uniform = 60.06, p=0.0000, n=50
- distribution_effect (severity25, all, 1.0): normal - uniform = 57.76, p=0.0000, n=50

## Outputs
- `river_adjacency_merged_runs.csv`
- `river_adjacency_seed_coverage.csv`
- `river_adjacency_summary_stats.csv`
- `river_adjacency_paired_tests.csv`
- heatmaps, line charts, boxplots, and distribution-effect bars as PNG files
