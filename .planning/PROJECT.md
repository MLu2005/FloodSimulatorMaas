# Flood Evacuation Simulation Engine

## What This Is

A reusable, modular discrete-time agent-based simulation engine for flood evacuation research on the Maastricht road network. It simulates evacuee movement as heterogeneous agents through a queue-based road network under stochastically generated geographic flood disruptions. Designed to answer specific research questions about integrated evacuation modeling, routing strategies, behavioral sensitivity, and the efficacy of municipal interventions.

## Core Value

The engine must correctly simulate the movement of boundedly rational, heterogeneous evacuee agents through a road network constrained by queue-based congestion and stochastic flood disruption. It must produce accurate evacuation metrics in order to evaluate baseline models, routing strategies, and structural/operational interventions across five strictly defined experimental scenarios.

## Requirements

### Validated

- ✓ Real Maastricht road graph from OSM (3,834 nodes, 9,456 directed edges) — existing
- ✓ Canonical network with speed, capacity, free-flow time, lane estimates — existing
- ✓ Parquet-based data pipeline with stable edge/node IDs — existing
- ✓ Pydantic-validated scenario configuration (YAML input) — v1.0
- ✓ Network loading from canonical parquet with immutable graph + exit validation — v1.0
- ✓ Mutable runtime state overlay (EdgeState/NetworkState) with live Dijkstra cost function — v1.0
- ✓ Geographic stochastic flood generation (computes probabilistic failure using elevation/water proximity) — v1.0
- ✓ Heterogeneous Agent-based demand model (handling departure delay, compliance, information access, bounded rationality) — v1.0
- ✓ Three core routing strategies: Static shortest-path, Adaptive rerouting, and Congestion-aware routing — v1.0
- ✓ Routing via Protocol interface for strategy plug-ins mapped to agent behavior — v1.0
- ✓ Discrete-time tick loop with 9 execution phases (including INTERVENE) — v1.0
- ✓ Queue-based movement with service capacity (outflow) and storage capacity (occupancy limit) with spillback — v1.0
- ✓ Trapped demand detection when no feasible path exists — v1.0
- ✓ Municipal Interventions integrated into tick loop: Pre-disaster (capacity, temporary links) and Post-disaster (contraflow, closures) — v1.0
- ✓ Per-tick state snapshots as structured data output — v1.0
- ✓ Run-level metrics: clearance time, total evacuated/trapped, mean travel time, bottleneck edges, and agent exposure — v1.0
- ✓ Batch experiment runner for parameter sweeps and baselines (deterministic vs stochastic, homogenous vs heterogeneous) — v1.0
- ✓ Validation framework (internal, face validity, empirical baselines) — v1.0

### Active

(See Current Milestone section below — v2.0 Phase 2 requirements)

### Validated in Phase 14 (result-persistence)

- ✓ Per-run CSV result persistence with cache-on-rerun — `flood_evac.output.csv_writer` writes `summary.csv`, `snapshots.csv`, `meta.json` atomically; `run_or_load` caches on `summary.csv` sentinel; `--force-rerun` flag bypasses cache (PER-01..PER-05)

### Validated in Phase 15 (per-agent-tracking)

- ✓ Per-agent travel-time tracker — `Agent.arrival_tick` recorded at EVACUATED transitions; `AgentResult` dataclass (8 fields) built by `MetricsCollector.build_result()`; `SimulationResult.per_agent` populated every run; `mean_travel_time` computed from real per-agent data (TRK-01, TRK-02, TRK-04)
- ✓ Per-agent CSV persistence — `csv_writer` writes `agents.csv` atomically (1 row/agent); `load_run_from_csv` reconstructs `per_agent`; v1 caches (no `agents.csv`) return `per_agent=[]` gracefully; `SCHEMA_VERSION` bumped to 2 (TRK-03)

## Current Milestone: v2.0 Phase 2

**Goal:** Deliver the full Phase 2 research package: result persistence, per-agent travel-time tracking, expanded stochastic flood models, scenario-sweep harness, visualization integration, pilot runs, validation, quantitative analysis, and final report.

**Scope:** Full-team deliverable. Each requirement carries an owner tag (OMAR | LARS | GEORGE | ALEXANDER | KRISTUPAS | MICHAL | TEAM). Omar plans and executes only OMAR-tagged phases; other phases are tracked here so the milestone remains a single source of truth across the group.

**Target features:**
- Per-run CSV result persistence with cache-on-rerun (OMAR)
- Per-agent travel-time tracker + per-agent CSV (OMAR)
- Stochastic flood model integration (lowest-point / source-based / rain) (LARS)
- Multi-scenario sweep harness producing comparable CSVs (GEORGE)
- Stochastic scenario YAMLs + ambulance agent type (ALEXANDER)
- Godot visualization fed from snapshot CSVs (KRISTUPAS / MICHAL)
- Pilot runs across all five research questions (TEAM)
- Validation against face-validity criteria + empirical baselines (TEAM)
- Quantitative analysis + final report (TEAM)

### Out of Scope

- Full hydrodynamic flood modeling (flood propagation over time) — engine accepts pre-computed stochastic configurations based on geographic data.
- Multimodal evacuation
- Lane-level microscopic modeling (signal phases, collisions)

## Context

- **Existing codebase**: `src/flood_evac/`
- **Data**: canonical_nodes.parquet, canonical_edges.parquet
- **Target Network**: Maastricht, Limburg, Netherlands. Connected graph. Median edge ~65m, mean speed ~34 kph.

## Constraints

- **Tech stack**: Python with existing dependencies (networkx, pydantic, pandas, etc.)
- **Units**: speeds in km/h (`speed_kph`); distances in meters (`length_m`)

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Boundedly rational agents | Proposal demands heterogeneous behavior (compliance, delay) | ✓ Good |
| Geographic Stochastic Floods | Exposure must be spatially realistic and uneven based on terrain | ✓ Good |
| All 3 Routing Strategies | Congestion-aware routing pulled into v1 (required for RQ3) | ✓ Good |
| Interventions in v1 | Prototype must natively handle interventions (RQ4) | ✓ Good |
| Batch Experiment Runner | Required to isolate independent variables for 5 main experiments | ✓ Good |

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd:transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd:complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-04-17 — Phase 15 (per-agent-tracking) complete*
