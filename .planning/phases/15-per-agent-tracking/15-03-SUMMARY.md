---
phase: 15-per-agent-tracking
plan: 03
subsystem: output
tags: [python, csv, agents-csv, persistence, per-agent, schema-version, TRK-03]

# Dependency graph
requires:
  - phase: 15-02-per-agent-tracking
    provides: SimulationResult.per_agent populated by MetricsCollector; AgentResult dataclass
  - phase: 14-result-persistence
    provides: csv_writer.py with write_run_to_csv, load_run_from_csv, _write_atomic pattern
provides:
  - agents.csv written atomically in every simulation run (TRK-03)
  - load_run_from_csv reconstructs per_agent list from agents.csv
  - Backward compatibility: v1 run dirs (no agents.csv) load with per_agent=[]
  - SCHEMA_VERSION=2 triggers warning on stale v1 cache loads
affects:
  - 14-result-persistence (smoke test updated to assert 4-file presence instead of 3)
  - Future VIZ-03 (agents.csv provides per-agent data for visualization)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "io.StringIO + csv.DictWriter + _write_atomic: same atomic write pattern as summary.csv/snapshots.csv"
    - "PacketStatus[row['status']] enum-by-name lookup for CSV deserialization"
    - "Graceful v1 backward compatibility: if agents_path.exists() guard"

key-files:
  created: []
  modified:
    - src/flood_evac/output/csv_writer.py
    - tests/test_output/test_csv_writer.py

key-decisions:
  - "SCHEMA_VERSION bumped from 1 to 2 fulfilling D-10 commitment from Phase 14 locked decisions"
  - "None values for arrival_tick and travel_time_sec serialized as empty string '' in CSV"
  - "PacketStatus serialized via .name (string 'EVACUATED'/'TRAPPED'); deserialized via PacketStatus[name]"
  - "xfail decorators removed from 4 TRK-03 stubs alongside csv_writer changes (not separate task)"

requirements-completed: [TRK-03]

# Metrics
duration: 12min
completed: 2026-04-16
---

# Phase 15 Plan 03: Per-Agent CSV Persistence Summary

**agents.csv written atomically in write_run_to_csv with PacketStatus enum serialization; loaded in load_run_from_csv with v1 backward compatibility; SCHEMA_VERSION bumped to 2 (TRK-03)**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-04-16T09:00:00Z
- **Completed:** 2026-04-16T09:12:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- `_AGENT_COLS` constant added matching the 8-column AgentResult field order
- `write_run_to_csv` writes agents.csv atomically using the same io.StringIO + _write_atomic pattern as summary.csv/snapshots.csv
- `load_run_from_csv` reconstructs per_agent list from agents.csv; missing agents.csv (v1 cache) returns per_agent=[] without error
- SCHEMA_VERSION bumped from 1 to 2, triggering UserWarning on stale v1 cache loads
- Smoke test updated: D-10 reservation assertion inverted to positive presence check with row-count and header validation
- All 4 TRK-03 xfail stubs turned green; full suite: 231 passed, 0 xfailed

## Task Commits

Each task was committed atomically:

1. **Task 1: Add agents.csv write/load to csv_writer, bump SCHEMA_VERSION to 2** - `ba687fb` (feat)
2. **Task 2: Update smoke test for agents.csv presence and row-count validation** - `921e467` (feat)

## Files Created/Modified

- `src/flood_evac/output/csv_writer.py` - Module docstring updated; SCHEMA_VERSION=2; _AGENT_COLS added; write block in write_run_to_csv; load block in load_run_from_csv; per_agent= in SimulationResult constructor
- `tests/test_output/test_csv_writer.py` - Removed xfail from 4 TRK-03 stubs; smoke test D-10 assertion inverted; row-count + header assertion added; comment updated to four-file presence

## Decisions Made

- SCHEMA_VERSION bumped to 2 in the same commit as agents.csv implementation (D-10 commitment from Phase 14 was "when Phase 15 lands")
- xfail decorator removal was included in Task 1 commit because strict=True xfails XPASS immediately upon implementation, causing test suite failure if not removed simultaneously
- None values for arrival_tick and travel_time_sec serialized as empty string "" to match existing summary.csv pattern for optional fields
- agents.csv write uses the same _write_atomic helper (tmp + os.replace) as all other CSV writes — consistent atomicity guarantee

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] xfail removals included in Task 1 commit (not Task 2)**

- **Found during:** Task 1 verification
- **Issue:** strict=True xfail stubs XPASS immediately upon csv_writer implementation, causing test suite failure if xfail decorators are not removed in the same commit as the code changes
- **Fix:** Removed all 4 `@pytest.mark.xfail(reason="Phase 15 not yet implemented", strict=True)` decorators alongside the csv_writer.py changes in Task 1's commit
- **Files modified:** tests/test_output/test_csv_writer.py
- **Commit:** ba687fb

## Issues Encountered

None. Implementation was clean: the _write_atomic + DictWriter pattern from Phase 14 extended naturally to agents.csv. The v1 backward compatibility test verified correctly (remove agents.csv after write, load returns per_agent=[]).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Phase 15 complete: TRK-01 through TRK-04 all satisfied
- 231 tests pass, 0 xfailed, 0 failures
- agents.csv available in every run dir for downstream VIZ-03 and analysis phases

---
*Phase: 15-per-agent-tracking*
*Completed: 2026-04-16*
