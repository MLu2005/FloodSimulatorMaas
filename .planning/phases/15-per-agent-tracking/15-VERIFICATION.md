---
phase: 15-per-agent-tracking
verified: 2026-04-16T21:30:00Z
status: passed
score: 14/14 must-haves verified
re_verification: false
---

# Phase 15: Per-Agent Tracking Verification Report

**Phase Goal:** Per-agent travel-time tracker + per-agent CSV
**Verified:** 2026-04-16T21:30:00Z
**Status:** passed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

All truths are drawn from the combined must_haves across plans 01, 02, and 03.

| #  | Truth                                                                                      | Status     | Evidence                                                                          |
|----|--------------------------------------------------------------------------------------------|------------|-----------------------------------------------------------------------------------|
| 1  | Agent dataclass has arrival_tick field, defaulting to None                                 | VERIFIED   | data.py line 89: `arrival_tick: int | None = None`                                |
| 2  | AgentResult dataclass exists with all 8 fields                                             | VERIFIED   | data.py lines 109-131: class with agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks |
| 3  | SimulationResult has per_agent: list[AgentResult] field                                    | VERIFIED   | data.py line 152: `per_agent: list[AgentResult] = field(default_factory=list)`   |
| 4  | EVACUATED agents get arrival_tick set at both transition sites in MovementEngine            | VERIFIED   | movement.py lines 153-154 and 156-157: `agent.arrival_tick = tick` at both EVACUATED sites |
| 5  | TRAPPED agents retain arrival_tick = None                                                  | VERIFIED   | No assignment to arrival_tick on TRAPPED path; defaults to None from Agent field  |
| 6  | MetricsCollector.build_result() constructs per_agent list from all agents                  | VERIFIED   | metrics.py lines 123-150: full per_agent list construction with AgentResult()     |
| 7  | mean_travel_time is computed from real per-agent data, not v1 approximation                | VERIFIED   | metrics.py lines 152-163: evacuated_times from per_agent; v1 approximation removed |
| 8  | Every simulation run writes agents.csv in the run directory                                | VERIFIED   | csv_writer.py lines 167-182: agents.csv write block with _write_atomic            |
| 9  | Cache-hit path loads agents.csv and reconstructs per_agent on SimulationResult             | VERIFIED   | csv_writer.py lines 227-242: agents.csv load block in load_run_from_csv           |
| 10 | Loading a v1 cached run (no agents.csv) returns per_agent=[] without crashing              | VERIFIED   | csv_writer.py line 230: `if agents_path.exists():` guard                          |
| 11 | SCHEMA_VERSION is 2                                                                        | VERIFIED   | csv_writer.py line 38: `SCHEMA_VERSION: int = 2`                                  |
| 12 | Smoke test asserts agents.csv IS written (D-10 reservation inverted)                       | VERIFIED   | test_csv_writer.py lines 193-200: positive assertion + row-count + header check   |
| 13 | All xfail stubs from Wave 0 turned green (14 tests)                                        | VERIFIED   | Full suite: 231 passed, 0 xfailed, 0 failed                                       |
| 14 | Existing tests pass (no regressions)                                                       | VERIFIED   | 231 passed — all pre-Phase-15 tests intact                                         |

**Score:** 14/14 truths verified

---

### Required Artifacts

| Artifact                                      | Provides                                                   | Exists | Substantive | Wired  | Status     |
|-----------------------------------------------|------------------------------------------------------------|--------|-------------|--------|------------|
| `tests/test_models/test_agent_result.py`      | TRK-01 + TRK-02 model-level tests                          | YES    | YES (62 lines, 4 tests) | Imports from flood_evac.models.data | VERIFIED |
| `tests/test_engine/test_movement.py`          | TRK-01 arrival_tick recording tests                        | YES    | YES (test_arrival_tick_set_on_evacuated, test_trapped_agent_has_no_arrival_tick) | Uses movement_engine fixture | VERIFIED |
| `tests/test_engine/test_metrics.py`           | TRK-02 per_agent + TRK-04 mean_travel_time tests           | YES    | YES (test_per_agent_list_populated_after_build_result, test_trapped_in_per_agent, test_mean_travel_time_real_not_approximation, test_mean_travel_time_none_when_zero_evacuated) | Calls engine.run() | VERIFIED |
| `tests/test_output/test_csv_writer.py`        | TRK-03 agents.csv write/load/v1-compat tests               | YES    | YES (test_agents_csv_written, test_agents_csv_row_count, test_agents_csv_load_roundtrip, test_v1_cache_no_agents_csv + updated smoke test) | Uses fake_result + minimal_config fixtures | VERIFIED |
| `src/flood_evac/models/data.py`               | AgentResult dataclass, Agent.arrival_tick, SimulationResult.per_agent | YES | YES (AgentResult lines 109-131, arrival_tick line 89, per_agent line 152) | Used by movement, metrics, csv_writer | VERIFIED |
| `src/flood_evac/engine/movement.py`           | arrival_tick recording at both EVACUATED transitions       | YES    | YES (step(tick), _process_queues(tick), 2x agent.arrival_tick = tick) | Called from simulation.py with tick | VERIFIED |
| `src/flood_evac/engine/simulation.py`         | tick parameter passed to movement_engine.step()            | YES    | YES (line 131: self.movement_engine.step(self.current_tick)) | Wires current_tick to MovementEngine | VERIFIED |
| `src/flood_evac/engine/metrics.py`            | per_agent list construction and real mean_travel_time      | YES    | YES (AgentResult import, per_agent loop lines 123-150, real mean_travel_time lines 152-163, per_agent=per_agent in SimulationResult constructor line 189) | Reads from demand_layer.all_agents | VERIFIED |
| `src/flood_evac/output/csv_writer.py`         | agents.csv write + load + SCHEMA_VERSION=2                 | YES    | YES (_AGENT_COLS constant, write block, load block, v1 guard, per_agent= in SimulationResult constructor) | Reads result.per_agent; writes agents.csv | VERIFIED |
| `tests/test_output/conftest.py`               | fake_result fixture with two AgentResult entries           | YES    | YES (lines 63-74: one EVACUATED + one TRAPPED AgentResult) | Used by all test_csv_writer.py tests | VERIFIED |

---

### Key Link Verification

| From                                  | To                              | Via                                             | Status  | Evidence                                                               |
|---------------------------------------|---------------------------------|-------------------------------------------------|---------|------------------------------------------------------------------------|
| `src/flood_evac/engine/simulation.py` | `src/flood_evac/engine/movement.py` | `step(self.current_tick)` call               | WIRED   | simulation.py line 131: `self.movement_engine.step(self.current_tick)` |
| `src/flood_evac/engine/movement.py`   | `src/flood_evac/models/data.py` | `agent.arrival_tick = tick` at EVACUATED sites  | WIRED   | movement.py lines 154 and 157: both EVACUATED branches set arrival_tick |
| `src/flood_evac/engine/metrics.py`    | `src/flood_evac/models/data.py` | `AgentResult(` construction in build_result()   | WIRED   | metrics.py line 107 import + lines 141-150: AgentResult() called per agent |
| `src/flood_evac/output/csv_writer.py` | `src/flood_evac/models/data.py` | `AgentResult` import for write/load             | WIRED   | csv_writer.py line 193: `from flood_evac.models.data import AgentResult, PacketStatus, SimulationResult, TickSnapshot` |
| `src/flood_evac/output/csv_writer.py` | `result.per_agent`              | `for ar in result.per_agent:` write loop        | WIRED   | csv_writer.py line 171: iterates per_agent; writes one row per AgentResult |
| `tests/test_models/test_agent_result.py` | `flood_evac.models.data`     | `from flood_evac.models.data import`            | WIRED   | test_agent_result.py line 6: import with try/except guard              |

---

### Data-Flow Trace (Level 4)

| Artifact                              | Data Variable  | Source                                   | Produces Real Data | Status    |
|---------------------------------------|----------------|------------------------------------------|--------------------|-----------|
| `csv_writer.write_run_to_csv`         | `result.per_agent` | MetricsCollector.build_result() via engine.run() | YES — constructed from all agents with real arrival_tick values | FLOWING |
| `metrics.MetricsCollector.build_result` | `per_agent`   | `demand_layer.all_agents` + `agent.arrival_tick` | YES — iterates actual agent objects; arrival_tick set by movement engine | FLOWING |
| `movement._process_queues`            | `agent.arrival_tick` | `tick` parameter from simulation.step() | YES — integer tick from current_tick counter | FLOWING |

No hollow props or disconnected static data sources found.

---

### Behavioral Spot-Checks

| Behavior                                      | Command                                                                                                    | Result                        | Status  |
|-----------------------------------------------|------------------------------------------------------------------------------------------------------------|-------------------------------|---------|
| Full test suite passes                        | `.venv/bin/pytest -x -q`                                                                                   | 231 passed in 0.89s           | PASS    |
| arrival_tick set at exactly 2 EVACUATED sites | `grep -c "agent.arrival_tick = tick" src/flood_evac/engine/movement.py`                                   | 2                             | PASS    |
| step() accepts tick parameter                 | `grep "def step(self, tick: int)" src/flood_evac/engine/movement.py`                                      | match found at line 170       | PASS    |
| simulation passes current_tick to movement    | `grep "movement_engine.step(self.current_tick)" src/flood_evac/engine/simulation.py`                      | match found at line 131       | PASS    |
| SCHEMA_VERSION is 2                           | `grep "SCHEMA_VERSION: int = 2" src/flood_evac/output/csv_writer.py`                                      | match found at line 38        | PASS    |
| v1 approximation removed                      | `grep "travel_ticks.*clearance\|clearance.*avg_departure" src/flood_evac/engine/metrics.py`               | NOT FOUND (good)              | PASS    |
| D-10 reservation comment removed              | `grep "NOTE (D-10)" src/flood_evac/output/csv_writer.py`                                                  | NOT FOUND (good)              | PASS    |
| Old negative agents.csv assertion removed     | `grep "assert not.*agents.csv" tests/test_output/test_csv_writer.py`                                      | NOT FOUND (good)              | PASS    |

---

### Requirements Coverage

| Requirement | Source Plans | Description                                                                                                               | Status    | Evidence                                                                       |
|-------------|-------------|---------------------------------------------------------------------------------------------------------------------------|-----------|--------------------------------------------------------------------------------|
| TRK-01      | 15-01, 15-02 | Agent records arrival_tick when transitioning to EVACUATED; departure_tick retained for travel time computation          | SATISFIED | Agent.arrival_tick field (data.py line 89); set at both EVACUATED sites in movement.py lines 154, 157 |
| TRK-02      | 15-01, 15-02 | SimulationResult exposes per_agent: list[AgentResult] with all 8 fields                                                  | SATISFIED | AgentResult dataclass (data.py lines 109-131); SimulationResult.per_agent (line 152); populated in metrics.py build_result() |
| TRK-03      | 15-01, 15-03 | Per-run CSV directory adds agents.csv (one row per agent) from per_agent, aligned with AgentResult schema                | SATISFIED | csv_writer.py write block (lines 167-182) + load block (lines 227-242); _AGENT_COLS matches AgentResult fields; v1 backward-compat guard |
| TRK-04      | 15-01, 15-02 | MetricsCollector.build_result() recomputes mean_travel_time from real per-agent arrival data (not v1 approximation)      | SATISFIED | metrics.py lines 152-163: evacuated_times list from per_agent.travel_time_sec; v1 (clearance_tick - avg_departure) fully removed |

No orphaned requirements — all four TRK IDs declared in plans match the four TRK IDs in REQUIREMENTS.md, all marked Complete.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| `src/flood_evac/models/data.py` | 44-46 | `TODO` comments in Packet class (num_people, heterogeneous vehicles) | Info | Pre-existing v2 scope notes, not introduced by Phase 15; no impact on Phase 15 goal |

No blockers. No stubs. No empty implementations introduced by Phase 15.

The single `# Replaces v1 approximation: ...` comment in metrics.py line 153 is a documentation comment, not a code smell — it correctly notes what was removed.

---

### Human Verification Required

None. All Phase 15 behaviors are verifiable programmatically:
- Field existence: checked via grep against data.py
- Wiring: checked via grep against call sites
- Test coverage: confirmed via pytest (231 passed, 0 xfailed)
- Data flow: traced from tick counter through movement engine to per_agent list to agents.csv

---

### Gaps Summary

No gaps. All must-haves verified across all three plans. The phase goal — per-agent travel-time tracker + per-agent CSV — is fully achieved:

- TRK-01: arrival_tick recorded on every evacuated agent at the exact moment of EVACUATED transition
- TRK-02: AgentResult dataclass with 8 fields; SimulationResult.per_agent populated after every run
- TRK-03: agents.csv written atomically in every run directory; loaded on cache hits; v1 backward-compatible
- TRK-04: mean_travel_time derived from real per-agent arrival_tick values, not the v1 (clearance - avg_departure) approximation

---

_Verified: 2026-04-16T21:30:00Z_
_Verifier: Claude (gsd-verifier)_
