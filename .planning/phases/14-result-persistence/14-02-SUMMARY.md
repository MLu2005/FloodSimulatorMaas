---
phase: 14-result-persistence
plan: 02
subsystem: persistence
tags: [csv, json, hashlib, atomic-write, cache, stdlib]

# Dependency graph
requires:
  - phase: 14-01
    provides: "Seven xfail pytest stubs defining the csv_writer acceptance contract, minimal_config and fake_result fixtures"
provides:
  - "flood_evac.output package (src/flood_evac/output/__init__.py + csv_writer.py)"
  - "SCHEMA_VERSION = 1 module constant"
  - "compute_cache_key: sha256(canonical_config_dump+seed)[:8] deterministic 8-char cache key"
  - "write_run_to_csv: atomic summary.csv + snapshots.csv + meta.json via os.replace"
  - "load_run_from_csv: round-trip reconstruction of SimulationResult with schema-version warning"
  - "run_or_load: cache-or-execute with wallclock timing; build_simulation at module level for monkeypatching"
  - "append_index_row: append-always index.csv with size-based header detection"
  - "load_index: deduplicates by (scenario, seed, config_hash) on read"
  - "agents.csv reserved (D-10 comment) but not written — Phase 15 hook honored"
affects:
  - 14-03-runner-cli-wiring
  - 14-04-smoke-validation
  - Phase 15 (per-agent tracking, agents.csv)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Module-level build_simulation import enables monkeypatch.setattr on flood_evac.output.csv_writer.build_simulation in tests"
    - "Atomic write via .tmp + os.replace: interrupted writes never produce a trusted partial summary.csv"
    - "Size-based header detection for append_index_row (avoid empty-file check that can race)"
    - "sort_keys=True + default=str in json.dumps for canonical, deterministic cache key"
    - "Lazy import of SimulationResult/TickSnapshot inside load_run_from_csv to avoid circular imports"

key-files:
  created:
    - "src/flood_evac/output/__init__.py"
    - "src/flood_evac/output/csv_writer.py"
  modified:
    - "tests/test_output/test_csv_writer.py"

key-decisions:
  - "Import build_simulation at module level (not lazy inside function body) so monkeypatch.setattr on flood_evac.output.csv_writer.build_simulation works correctly in tests — plan template note said 'lazy import' but monkeypatching requires a module-level name binding"
  - "load_run_from_csv imports SimulationResult/TickSnapshot lazily (inside function) to avoid circular imports — these are only needed at call time"
  - "Size-based header detection in append_index_row: check index_path.stat().st_size > 0, not just index_path.exists() — handles race between create and write"

patterns-established:
  - "Module-level-import-for-monkeypatching: import build_simulation at top of csv_writer.py so monkeypatch.setattr can intercept it; lazy imports inside function bodies are NOT monkeypatchable via module attribute"
  - "atomic-write helper: _write_atomic writes .tmp then os.replace — sentinel file (summary.csv) only appears after successful write"

requirements-completed:
  - PER-01
  - PER-02
  - PER-03
  - PER-05

# Metrics
duration: 8min
completed: 2026-04-15
---

# Phase 14 Plan 02: CSV Writer Summary

**stdlib-only flood_evac.output.csv_writer module: atomic CSV/JSON persistence, sha256 cache key, cache-or-execute run_or_load, and append-dedup index.csv — all 7 xfail stubs now passing**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-04-15T10:27:30Z
- **Completed:** 2026-04-15T10:35:58Z
- **Tasks:** 1 (TDD — implementation to flip 7 xfail stubs)
- **Files modified:** 3

## Accomplishments
- Created `flood_evac.output` package with all seven public names exported from `__init__.py`
- Implemented `csv_writer.py` (~195 lines, stdlib-only): SCHEMA_VERSION, compute_cache_key, write_run_to_csv, load_run_from_csv, run_or_load, append_index_row, load_index
- All three output files written atomically (`.tmp` + `os.replace`) — no partial `summary.csv` possible
- agents.csv reservation comment present (D-10 Phase 15 hook honored)
- Removed all 7 xfail decorators from test file — 7/7 tests now pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Create flood_evac.output package with csv_writer module** - `e437225` (feat)

## Files Created/Modified
- `src/flood_evac/output/__init__.py` - Package marker re-exporting all 7 public names
- `src/flood_evac/output/csv_writer.py` - Full persistence API: SCHEMA_VERSION=1, compute_cache_key, write_run_to_csv, load_run_from_csv, run_or_load, append_index_row, load_index, _write_atomic helper
- `tests/test_output/test_csv_writer.py` - Removed all 7 xfail decorators; tests now pass

## Decisions Made
- Imported `build_simulation` at module level (not lazily inside `run_or_load` body) so `monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", ...)` works in tests. The plan template comment said "lazy import to avoid circular imports and enable monkeypatching" — in practice, lazy imports inside function bodies are NOT accessible via module attribute patching. Since csv_writer is not imported by the experiment package, there is no circular import risk from a top-level import.
- Used size-based header detection in `append_index_row` (`st_size > 0`) instead of mere existence check to prevent race conditions on first write.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Module-level import of build_simulation for monkeypatching compatibility**
- **Found during:** Task 1 (analyzing test stubs from Plan 01)
- **Issue:** Plan template specified `from flood_evac.experiment.factory import build_simulation` inside `run_or_load` function body, but tests use `monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", _fake_build)` — this requires `build_simulation` to be a module-level attribute. Lazy imports inside function bodies create local bindings that are invisible to monkeypatching.
- **Fix:** Moved import to module level. No circular import risk because the experiment package never imports from flood_evac.output.
- **Files modified:** src/flood_evac/output/csv_writer.py
- **Verification:** `test_cache_hit_skips_engine`, `test_force_rerun_bypasses_cache`, `test_atomic_write_no_partial` all pass with monkeypatched build_simulation.
- **Committed in:** e437225 (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 bug — plan template inconsistency between lazy import and monkeypatching requirement)
**Impact on plan:** Essential fix for correctness. No scope creep. The plan's own test stubs defined the monkeypatching contract; the implementation comment was inconsistent with those tests.

## Issues Encountered
- Plan 01 files (test_output/ package) were committed to a different git worktree branch (`worktree-agent-a3d99172`) and not yet on main. Resolved by merging that branch before implementing. Main planning files (STATE.md, etc.) were also on a separate branch; merged both before starting.

## Known Stubs
None — all 7 tests pass. No placeholder values remain.

## Next Phase Readiness
- Plan 03 (runner/CLI wiring) can import `from flood_evac.output.csv_writer import run_or_load` as a one-liner wire-in
- Plan 04 (smoke validation) can run against real scenario YAML and verify files are created on disk
- PER-04 (index.csv wired into ExperimentRunner) lands in Plan 03 — append_index_row is ready to be called

---
*Phase: 14-result-persistence*
*Completed: 2026-04-15*
