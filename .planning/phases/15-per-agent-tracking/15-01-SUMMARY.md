---
phase: 15-per-agent-tracking
plan: "01"
subsystem: test-scaffolding
tags: [tdd, xfail, wave-0, TRK-01, TRK-02, TRK-03, TRK-04]
dependency_graph:
  requires: []
  provides: [TRK-01-stubs, TRK-02-stubs, TRK-03-stubs, TRK-04-stubs]
  affects: [15-02-PLAN, 15-03-PLAN]
tech_stack:
  added: []
  patterns: [xfail-strict, import-guard-skipif, wave-0-scaffolding]
key_files:
  created:
    - tests/test_models/test_agent_result.py
  modified:
    - tests/test_engine/test_movement.py
    - tests/test_engine/test_metrics.py
    - tests/test_output/test_csv_writer.py
decisions:
  - "test_trapped_agent_has_no_arrival_tick stub was fixed to assert hasattr(agent, 'arrival_tick') first, because the original or-condition passed immediately (Agent has no field yet) causing XPASS with strict=True"
metrics:
  duration_minutes: 12
  completed_date: "2026-04-16"
  tasks_completed: 2
  files_created: 1
  files_modified: 3
---

# Phase 15 Plan 01: Per-Agent Tracking Test Scaffolding Summary

**One-liner:** 14 xfail Wave-0 stubs covering TRK-01 (Agent.arrival_tick), TRK-02 (AgentResult dataclass + SimulationResult.per_agent), TRK-03 (agents.csv write/load/v1-compat), and TRK-04 (mean_travel_time from real per-agent data) — existing 217 tests unchanged.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Create test_agent_result.py with TRK-01 + TRK-02 model stubs | a3a0c51 | tests/test_models/test_agent_result.py |
| 2 | Add TRK-01/02/03/04 xfail stubs to existing test files | 86316a5 | test_movement.py, test_metrics.py, test_csv_writer.py |

## Stub Inventory

| Stub | File | Requirement |
|------|------|-------------|
| test_agent_has_arrival_tick_field | test_agent_result.py | TRK-01 |
| test_agent_result_dataclass_has_8_fields | test_agent_result.py | TRK-02 |
| test_agent_result_trapped_has_none_arrival | test_agent_result.py | TRK-02 |
| test_simulation_result_has_per_agent_field | test_agent_result.py | TRK-02 |
| test_arrival_tick_set_on_evacuated | test_movement.py | TRK-01 |
| test_trapped_agent_has_no_arrival_tick | test_movement.py | TRK-01 |
| test_per_agent_list_populated_after_build_result | test_metrics.py | TRK-02 |
| test_trapped_in_per_agent | test_metrics.py | TRK-02 |
| test_mean_travel_time_real_not_approximation | test_metrics.py | TRK-04 |
| test_mean_travel_time_none_when_zero_evacuated | test_metrics.py | TRK-04 |
| test_agents_csv_written | test_csv_writer.py | TRK-03 |
| test_agents_csv_row_count | test_csv_writer.py | TRK-03 |
| test_agents_csv_load_roundtrip | test_csv_writer.py | TRK-03 |
| test_v1_cache_no_agents_csv | test_csv_writer.py | TRK-03 |

**Total: 14 xfail stubs**

## Verification

```
$ .venv/bin/pytest -x -q
217 passed, 14 xfailed in 1.08s
```

All 217 pre-existing tests pass. All 14 Phase 15 stubs xfail (strict=True). Zero regressions.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed XPASS on test_trapped_agent_has_no_arrival_tick**
- **Found during:** Task 2 verification
- **Issue:** The original stub used `assert not hasattr(agent, "arrival_tick") or agent.arrival_tick is None`. Since Agent does not have `arrival_tick` yet (Phase 15 not implemented), `not hasattr(...)` evaluated to True immediately, causing the test to PASS rather than XFAIL. With `strict=True`, this becomes a hard FAILED.
- **Fix:** Changed assertion to `assert hasattr(agent, "arrival_tick"), "..."` followed by `assert agent.arrival_tick is None`. This correctly xfails because Agent lacks the field.
- **Files modified:** tests/test_engine/test_movement.py
- **Commit:** 86316a5 (included in Task 2 commit)

## Known Stubs

All 14 stubs in this plan are intentional xfail stubs. They represent Wave 0 scaffolding and are expected to remain xfail until Phase 15 Wave 1 implementation (15-02-PLAN.md).

## Self-Check: PASSED

- tests/test_models/test_agent_result.py: FOUND
- tests/test_engine/test_movement.py: FOUND (modified)
- tests/test_engine/test_metrics.py: FOUND (modified)
- tests/test_output/test_csv_writer.py: FOUND (modified)
- Commit a3a0c51: FOUND
- Commit 86316a5: FOUND
