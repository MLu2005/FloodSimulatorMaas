# Roadmap: Flood Evacuation Simulation Engine

**Updated:** 2026-04-16

## Milestones

- ✅ **v1.0 Prototype Engine** — Phases 1-13 (shipped 2026-03-27)
- 🔲 **v2.0 Phase 2** — Phases 14-23 (in progress, started 2026-04-15)

## Phases

<details>
<summary>✅ v1.0 Prototype Engine (Phases 1-13) — SHIPPED 2026-03-27</summary>

- [x] Phase 1: Configuration and Data Models (4/4 plans) — completed 2026-03-27
- [x] Phase 2: Network Loading (2/2 plans) — completed 2026-03-26
- [x] Phase 3: Network Runtime State (3/3 plans) — completed 2026-03-26
- [x] Phase 4: Hazard Layer (3/3 plans) — completed 2026-03-27
- [x] Phase 5: Demand Layer (1/1 plans) — completed 2026-03-26
- [x] Phase 6: Routing Layer (1/1 plans) — completed 2026-03-26
- [x] Phase 7: Movement Engine (1/1 plans) — completed 2026-03-27
- [x] Phase 8: Simulation Kernel (1/1 plans) — completed 2026-03-27
- [x] Phase 9: Metrics and Output (2/2 plans) — completed 2026-03-27
- [x] Phase 10: Experiment Runner (1/1 plans) — completed 2026-03-27
- [x] Phase 11: CLI and Packaging (1/1 plans) — completed 2026-03-27
- [x] Phase 12: Verification Artifacts (1/1 plans) — completed 2026-03-27
- [x] Phase 13: Intervention and Behavior Fixes (1/1 plans) — completed 2026-03-27

</details>

### v2.0 Phase 2 Milestone

- [x] **Phase 14: Result Persistence** — Every simulation run writes structured CSVs; cache-on-rerun skips redundant execution
- [x] **Phase 15: Per-Agent Tracking** — Engine records per-agent travel time; agents.csv output enables downstream viz and analysis (completed 2026-04-17)
- [ ] **Phase 16: Stochastic Hazards** — Three pluggable flood models (lowest-point, source-propagation, rainfall) behind existing factory
- [ ] **Phase 17: Scenario Configs — Ambulance + Stochastic YAMLs** — Ambulance agent type with priority routing; three new stochastic scenario YAMLs
- [ ] **Phase 18: Scenario Sweep Harness** — sweep.yaml-driven multi-scenario runner producing sweep_summary.csv; reuses PER layer
- [ ] **Phase 19: Godot Visualization** — Godot client renders Maastricht network, flood overlay, animated agents, and 3D buildings from CSV replay
- [ ] **Phase 20: Pilot Runs** — Five RQ pilots executed across all scenario combinations producing indexed result CSVs
- [ ] **Phase 21: Validation** — Face validity sign-off, internal sanity tests, empirical baseline comparison documented
- [ ] **Phase 22: Analysis** — Statistical comparison, bottleneck-edge frequency, and three RQ plots produced from pilot CSVs
- [ ] **Phase 23: Report** — Final Phase 2 report drafted, Gantt updated, submission PDF ready

## Phase Details

### Phase 14: Result Persistence
**Owner**: OMAR
**Goal**: Users can run any simulation and find a structured, cache-safe CSV directory on disk; re-running the same config+seed returns instantly from cache
**Depends on**: Phase 13 (v1.0 engine complete)
**Requirements**: PER-01, PER-02, PER-03, PER-04, PER-05
**Success Criteria** (what must be TRUE):
  1. A completed simulation run produces `results/<scenario>__seed<N>__<hash>/summary.csv`, `snapshots.csv`, and `meta.json` on disk
  2. Calling `run_or_load()` a second time with the same config and seed returns the cached result without re-invoking the engine
  3. Changing only YAML whitespace or key order does not invalidate the cache (same hash8)
  4. `results/index.csv` gains one row per seed after each batch experiment run
  5. An interrupted write leaves no corrupt cached file (`.tmp` rename pattern verified)
**Plans**: 4 plans
  - [x] 14-01-test-scaffolding-PLAN.md — .gitignore + tests/test_output/ scaffolding with 7 xfail stubs
  - [x] 14-02-csv-writer-PLAN.md — flood_evac.output.csv_writer core module (run_or_load, write, load, cache key, atomic writes, index helpers)
  - [x] 14-03-runner-cli-wiring-PLAN.md — ExperimentRunner + __main__ CLI wiring with --force-rerun flag + per-seed index.csv append
  - [x] 14-04-smoke-validation-PLAN.md — end-to-end CLI smoke test + VALIDATION.md finalization

### Phase 15: Per-Agent Tracking
**Owner**: OMAR
**Goal**: Users can open `agents.csv` after any run and inspect every agent's departure tick, arrival tick, travel time, route length, and exposure
**Depends on**: Phase 14 (persistence layer must exist to write agents.csv)
**Requirements**: TRK-01, TRK-02, TRK-03, TRK-04
**Success Criteria** (what must be TRUE):
  1. Each evacuated agent has a non-null `arrival_tick` recorded in `SimulationResult.per_agent`
  2. `agents.csv` contains one row per agent with all `AgentResult` fields (agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks)
  3. `mean_travel_time` in `summary.csv` is recomputed from real per-agent arrival data, not the v1 approximation
  4. Trapped agents appear in `agents.csv` with status=TRAPPED and null arrival_tick
**Plans**: 3 plans
  - [x] 15-01-PLAN.md — Wave 0 xfail test scaffolding (14 stubs across 4 test files for TRK-01..TRK-04)
  - [x] 15-02-PLAN.md — Agent.arrival_tick + AgentResult dataclass + per_agent in MetricsCollector + real mean_travel_time
  - [x] 15-03-PLAN.md — agents.csv write/load in csv_writer.py + SCHEMA_VERSION bump to 2 + smoke test update

### Phase 16: Stochastic Hazards
**Owner**: LARS
**Goal**: Scenario configs can select among three distinct flood generation methods, each producing spatially realistic edge-failure probabilities without code changes
**Depends on**: Phase 13 (v1.0 hazard layer), Phase 17 coordinates on YAML interface
**Requirements**: STO-01, STO-02, STO-03, STO-04
**Success Criteria** (what must be TRUE):
  1. Setting `StochasticHazardConfig.method = "lowest_point"` floods topographically low edges preferentially
  2. Setting `method = "source_propagation"` floods edges proportionally to proximity to configured source nodes
  3. Setting `method = "rainfall"` scales flood probability by local catchment area and saturation
  4. All three methods are exercisable by changing only the YAML scenario config (no Python code changes required by the caller)
**Plans**: TBD

### Phase 17: Scenario Configs — Ambulance + Stochastic YAMLs
**Owner**: ALEXANDER
**Goal**: Ambulance agents exist as a first-class agent type with priority routing, and three stochastic scenario YAMLs cover the research baseline and two flood variants
**Depends on**: Phase 16 (stochastic flood methods must exist before YAML can reference them)
**Requirements**: AMB-01, AMB-02, AMB-03
**Success Criteria** (what must be TRUE):
  1. An ambulance agent defined in a YAML scenario bypasses queue spillback proportional to its `priority_factor`
  2. An ambulance agent stays idle on its configured node until a flood event activates it, then routes to a destination (hospital) node
  3. Three scenario YAMLs are present: (a) stochastic baseline, (b) heavy-source flooding, (c) rainfall scenario — each runnable end-to-end with the engine
**Plans**: TBD

### Phase 18: Scenario Sweep Harness
**Owner**: GEORGE
**Goal**: A single `sweep.yaml` invocation executes all specified scenario-seed-experiment combinations, skips cached runs, and produces a `sweep_summary.csv` for cross-scenario comparison
**Depends on**: Phase 14 (PER layer for cache-on-rerun), Phase 17 (scenario YAMLs must exist to sweep over)
**Requirements**: SWP-01, SWP-02, SWP-03
**Success Criteria** (what must be TRUE):
  1. Running the sweep harness with a `sweep.yaml` that lists three scenarios × five seeds produces 15 result directories, skipping any already cached
  2. `sweep_summary.csv` contains one row per (scenario × experiment_id) with mean, std, and 95% CI of clearance time, evacuated, and trapped
  3. Passing `--rq rq3_routing` to the sweep harness runs only the RQ3 subset of configured scenarios
**Plans**: TBD

### Phase 19: Godot Visualization
**Owner**: KRISTUPAS, MICHAL
**Goal**: A Godot client can replay any completed simulation run from CSV files — showing the road network, flood progression, and animated agents — without re-running the Python engine
**Depends on**: Phase 15 (agents.csv must exist for agent animation), Phase 14 (snapshots.csv for flood overlay)
**Requirements**: VIZ-01, VIZ-02, VIZ-03, VIZ-04, VIZ-05
**Success Criteria** (what must be TRUE):
  1. The Godot client loads and renders the Maastricht road network from canonical parquet files with zoom and pan controls
  2. The flood-state overlay updates per tick from `snapshots.csv`, visually distinguishing flooded from passable edges
  3. Agent meshes appear at correct positions and animate tick-by-tick based on `agents.csv` and per-tick edge occupancy data
  4. A full simulation replay runs from CSV files alone with no Python engine invocation
  5. 3D building extrusions from OSM building polygons are visible in the scene
**Plans**: TBD
**UI hint**: yes

### Phase 20: Pilot Runs
**Owner**: TEAM
**Goal**: All five research-question pilots have been executed and their result CSVs are indexed and available for validation and analysis
**Depends on**: Phase 18 (sweep harness), Phase 16 (stochastic hazards), Phase 17 (ambulance + YAMLs)
**Requirements**: PLT-01, PLT-02, PLT-03, PLT-04, PLT-05
**Success Criteria** (what must be TRUE):
  1. RQ1 pilot results (deterministic vs stochastic flood, default agents) are present in `results/index.csv`
  2. RQ3 pilot results (static vs adaptive vs congestion_aware across stochastic floods) are indexed and non-empty
  3. RQ4 pilot results (none vs contraflow vs capacity additions) are indexed
  4. RQ5 pilot results (compliance + information-access sensitivity sweep) are indexed
  5. RQ3.5 interaction pilot (routing × intervention × behavior) is indexed and complete
**Plans**: TBD

### Phase 21: Validation
**Owner**: TEAM
**Goal**: Pilot outputs are confirmed internally consistent, face-valid by team review, and within plausible range of literature baselines
**Depends on**: Phase 20 (pilot runs must complete before validation)
**Requirements**: VAL-01, VAL-02, VAL-03
**Success Criteria** (what must be TRUE):
  1. At least two team members have reviewed pilot snapshots and signed off on face validity (no obviously wrong agent behavior)
  2. Automated sanity checks pass: no negative agent counts, monotonically increasing tick, evacuated + trapped ≤ total agents at all ticks
  3. Mean clearance time is within a documented plausible range compared to a literature reference, recorded in VALIDATION.md
**Plans**: TBD

### Phase 22: Analysis
**Owner**: TEAM
**Goal**: Quantitative findings for each research question are produced from pilot CSVs and expressed as statistics and plots
**Depends on**: Phase 21 (validation must pass before analysis is trusted)
**Requirements**: ANA-01, ANA-02, ANA-03
**Success Criteria** (what must be TRUE):
  1. Mean, std, and 95% CI per RQ are computed from `index.csv` and presented in a summary table
  2. A bottleneck-edge frequency table identifies which edges appear most often across pilot runs
  3. Three plots are produced: clearance time vs routing strategy (RQ3), clearance time vs intervention type (RQ4), exposure vs compliance rate (RQ5)
**Plans**: TBD

### Phase 23: Report
**Owner**: TEAM
**Goal**: A submission-ready Phase 2 report PDF exists capturing engine architecture, pilot results, validation, and analysis
**Depends on**: Phase 22 (analysis and plots must exist before report can be finalized)
**Requirements**: RPT-01, RPT-02, RPT-03
**Success Criteria** (what must be TRUE):
  1. Report draft contains all required sections: Engine Architecture, Pilot Setup, Results per RQ, Validation, Limitations, Future Work
  2. Updated Gantt chart reflecting actual Phase 2 timeline is included in or alongside the report
  3. A submission-ready PDF is produced and confirmed readable
**Plans**: TBD

## Progress

| Phase | Milestone | Plans Complete | Status | Completed |
|-------|-----------|----------------|--------|-----------|
| 1. Configuration and Data Models | v1.0 | 4/4 | Complete | 2026-03-27 |
| 2. Network Loading | v1.0 | 2/2 | Complete | 2026-03-26 |
| 3. Network Runtime State | v1.0 | 3/3 | Complete | 2026-03-26 |
| 4. Hazard Layer | v1.0 | 3/3 | Complete | 2026-03-27 |
| 5. Demand Layer | v1.0 | 1/1 | Complete | 2026-03-26 |
| 6. Routing Layer | v1.0 | 1/1 | Complete | 2026-03-26 |
| 7. Movement Engine | v1.0 | 1/1 | Complete | 2026-03-27 |
| 8. Simulation Kernel | v1.0 | 1/1 | Complete | 2026-03-27 |
| 9. Metrics and Output | v1.0 | 2/2 | Complete | 2026-03-27 |
| 10. Experiment Runner | v1.0 | 1/1 | Complete | 2026-03-27 |
| 11. CLI and Packaging | v1.0 | 1/1 | Complete | 2026-03-27 |
| 12. Verification Artifacts | v1.0 | 1/1 | Complete | 2026-03-27 |
| 13. Intervention and Behavior Fixes | v1.0 | 1/1 | Complete | 2026-03-27 |
| 14. Result Persistence | v2.0 | 4/4 | Complete    | 2026-04-15 |
| 15. Per-Agent Tracking | v2.0 | 3/3 | Complete    | 2026-04-17 |
| 16. Stochastic Hazards | v2.0 | 0/? | Not started | - |
| 17. Scenario Configs — Ambulance + Stochastic YAMLs | v2.0 | 0/? | Not started | - |
| 18. Scenario Sweep Harness | v2.0 | 0/? | Not started | - |
| 19. Godot Visualization | v2.0 | 0/? | Not started | - |
| 20. Pilot Runs | v2.0 | 0/? | Not started | - |
| 21. Validation | v2.0 | 0/? | Not started | - |
| 22. Analysis | v2.0 | 0/? | Not started | - |
| 23. Report | v2.0 | 0/? | Not started | - |

---
*Roadmap created: 2026-03-24*
*Last updated: 2026-04-16*
