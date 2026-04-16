# Requirements: v2.0 Phase 2

**Milestone:** v2.0 Phase 2 (Research deliverable)
**Defined:** 2026-04-15
**Owner tagging:** Each requirement carries an owner — `OMAR`, `LARS`, `GEORGE`, `ALEXANDER`, `KRISTUPAS`, `MICHAL`, `TEAM`. Omar plans/executes only OMAR-tagged requirements; other rows are tracked here for milestone coherence but executed by their owners.

---

## v2 Requirements

### Result Persistence (OMAR)

- [x] **PER-01** — Every simulation run writes its `SimulationResult` to a per-run CSV directory (`results/<scenario>__seed<N>__<config_hash8>/`) containing `summary.csv`, `snapshots.csv`, and `meta.json` capturing the full `ScenarioConfig` dump plus git SHA and timestamp.
- [x] **PER-02** — A `run_or_load(config, seed, results_dir, force=False)` API skips engine execution and returns the cached `SimulationResult` when `summary.csv` already exists for the same canonical-config hash + seed.
- [x] **PER-03** — Cache key derives from `sha256(canonical_pydantic_config_dump + seed)[:8]` so YAML whitespace/key-order changes do not invalidate cache; a `--force-rerun` CLI flag bypasses cache.
- [x] **PER-04** — `ExperimentRunner.run_experiment` writes one row per seed to `results/index.csv` (scenario, experiment_id, seed, config_hash, clearance_time, total_evacuated, total_trapped) for batch comparison.
- [x] **PER-05** — Atomic writes (`*.tmp` + rename) so an interrupted run cannot leave a corrupted cached file that future runs would trust.

### Per-Agent Tracking (OMAR)

- [x] **TRK-01** — `Agent` records `arrival_tick` when it transitions to `EVACUATED` and the engine retains the original `departure_tick` (post-delay) so per-agent travel time is computable.
- [x] **TRK-02** — `SimulationResult` exposes a `per_agent: list[AgentResult]` field with `agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks`.
- [x] **TRK-03** — Per-run CSV directory adds `agents.csv` (one row per agent) populated from `per_agent`, fully aligned with the `AgentResult` schema.
- [x] **TRK-04** — `MetricsCollector.build_result()` recomputes `mean_travel_time` from real per-agent arrival data instead of the v1 `(clearance - mean_departure) * tick_dur` approximation.

### Stochastic Hazards (LARS)

- [ ] **STO-01** — Lowest-point flood model: assigns flood probability to edges by inverse elevation (lowest topographic points flood first), exposed as a `StochasticHazardConfig.method = "lowest_point"`.
- [ ] **STO-02** — Source-based flood model: simulates water arriving from configured source nodes (e.g., Maas River bank), with edge probability decaying by graph distance from sources (`method = "source_propagation"`).
- [ ] **STO-03** — Rain-driven flood model: edge probability scales with local catchment area + saturation curve (`method = "rainfall"`).
- [ ] **STO-04** — All three models are pluggable behind the existing `build_hazard_schedule` factory and are exercised in scenario YAMLs without code changes.

### Scenario Configs (ALEXANDER)

- [ ] **AMB-01** — `AgentType.AMBULANCE` enum value with edge-priority routing (ambulances bypass queue spillback proportional to a `priority_factor`).
- [ ] **AMB-02** — Ambulance agents are idle on a configured node until activated by a flood event, then route to a destination node (hospital).
- [ ] **AMB-03** — At least three new stochastic-flood scenario YAMLs cover (a) baseline, (b) heavy-source flooding, (c) rainfall scenario.

### Scenario Sweeps (GEORGE)

- [ ] **SWP-01** — Scenario-sweep harness reads a `sweep.yaml` listing scenarios + seeds + experiment overrides and writes one CSV per run via the OMAR persistence layer (no duplicate-run cost).
- [ ] **SWP-02** — Sweep harness emits a `sweep_summary.csv` aggregating mean/std clearance-time, evacuated, trapped per (scenario × experiment_id).
- [ ] **SWP-03** — Sweep harness reuses `ExperimentRunner` and supports filter flags (`--rq rq3_routing` etc.) to run a subset.

### Visualization (KRISTUPAS, MICHAL)

- [ ] **VIZ-01** — Godot client loads OSM map background, supports zoom + pan, and renders the Maastricht network from canonical_nodes/canonical_edges parquet (KRISTUPAS).
- [ ] **VIZ-02** — Water-level overlay renders flood state per tick from `snapshots.csv` (KRISTUPAS).
- [ ] **VIZ-03** — Vehicle/agent meshes are placed and animated tick-by-tick from per-agent CSV (`agents.csv` + per-tick edge occupancy) (MICHAL).
- [ ] **VIZ-04** — Visualization engine integrates a single simulation run and replays it from CSV without re-invoking the Python engine (MICHAL).
- [ ] **VIZ-05** — 3D building extrusions rendered from OSM building polygons (KRISTUPAS).

### Pilot Runs (TEAM)

- [ ] **PLT-01** — Execute RQ1 baseline pilot: deterministic vs stochastic flood with default agents.
- [ ] **PLT-02** — Execute RQ3 routing pilot: static vs adaptive vs congestion_aware across stochastic floods.
- [ ] **PLT-03** — Execute RQ4 intervention pilot: none vs contraflow vs capacity additions.
- [ ] **PLT-04** — Execute RQ5 behavioral pilot: compliance + information-access sensitivity sweep.
- [ ] **PLT-05** — Execute RQ3.5 interaction pilot combining routing × intervention × behavior.

### Validation (TEAM)

- [ ] **VAL-01** — Face-validity check: pilot snapshots inspected by 2+ team members and signed off.
- [ ] **VAL-02** — Internal sanity tests: no negative agent counts, monotonically increasing tick, evacuated + trapped ≤ total agents at all ticks.
- [ ] **VAL-03** — Empirical baseline comparison: mean clearance time within plausible range vs literature reference (documented in VALIDATION.md).

### Analysis (TEAM)

- [ ] **ANA-01** — Statistical comparison across seeds (mean, std, 95% CI) per RQ produced from `index.csv`.
- [ ] **ANA-02** — Bottleneck-edge frequency analysis across pilot runs (which edges appear in `bottleneck_edges` most often).
- [ ] **ANA-03** — Plots: clearance time vs strategy (RQ3), clearance time vs intervention (RQ4), exposure vs compliance (RQ5).

### Report (TEAM)

- [ ] **RPT-01** — Final Phase 2 report draft with sections: Engine Architecture, Pilot Setup, Results per RQ, Validation, Limitations, Future Work.
- [ ] **RPT-02** — Updated Gantt chart reflecting actual Phase 2 timeline.
- [ ] **RPT-03** — Submission-ready PDF.

---

## Future Requirements (deferred beyond v2.0)

- Multimodal evacuation (bus, bicycle, pedestrian)
- Lane-level microscopic modeling
- Real-time hydrodynamic flood propagation
- Per-agent psychological state model

## Out of Scope

- Mobile or web UI for the engine — Godot client suffices for v2.
- CI/CD release pipeline — academic deliverable, not productized.
- Multi-city portability — Maastricht-only by design.

---

## Traceability

| REQ-ID | Phase | Status |
|--------|-------|--------|
| PER-01 | Phase 14 | Complete |
| PER-02 | Phase 14 | Complete |
| PER-03 | Phase 14 | Complete |
| PER-04 | Phase 14 | Complete |
| PER-05 | Phase 14 | Complete |
| TRK-01 | Phase 15 | Complete |
| TRK-02 | Phase 15 | Complete |
| TRK-03 | Phase 15 | Complete |
| TRK-04 | Phase 15 | Complete |
| STO-01 | Phase 16 | Pending |
| STO-02 | Phase 16 | Pending |
| STO-03 | Phase 16 | Pending |
| STO-04 | Phase 16 | Pending |
| AMB-01 | Phase 17 | Pending |
| AMB-02 | Phase 17 | Pending |
| AMB-03 | Phase 17 | Pending |
| SWP-01 | Phase 18 | Pending |
| SWP-02 | Phase 18 | Pending |
| SWP-03 | Phase 18 | Pending |
| VIZ-01 | Phase 19 | Pending |
| VIZ-02 | Phase 19 | Pending |
| VIZ-03 | Phase 19 | Pending |
| VIZ-04 | Phase 19 | Pending |
| VIZ-05 | Phase 19 | Pending |
| PLT-01 | Phase 20 | Pending |
| PLT-02 | Phase 20 | Pending |
| PLT-03 | Phase 20 | Pending |
| PLT-04 | Phase 20 | Pending |
| PLT-05 | Phase 20 | Pending |
| VAL-01 | Phase 21 | Pending |
| VAL-02 | Phase 21 | Pending |
| VAL-03 | Phase 21 | Pending |
| ANA-01 | Phase 22 | Pending |
| ANA-02 | Phase 22 | Pending |
| ANA-03 | Phase 22 | Pending |
| RPT-01 | Phase 23 | Pending |
| RPT-02 | Phase 23 | Pending |
| RPT-03 | Phase 23 | Pending |
