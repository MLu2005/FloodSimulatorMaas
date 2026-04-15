---
phase: 14-result-persistence
plan: 01
subsystem: testing
tags: [pytest, gitignore, xfail, csv_writer, test-scaffolding]

# Dependency graph
requires: []
provides:
  - ".gitignore with results/* carve-out: results/checked_in/ is commitable baseline"
  - "tests/test_output/ pytest package with conftest fixtures"
  - "Seven xfail test stubs for PER-01..PER-05 (csv_writer acceptance contract)"
affects:
  - 14-02-csv-writer
  - 14-03-runner-cli-wiring
  - 14-04-smoke-validation

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "xfail(strict=False) for TDD stubs that import not-yet-existing modules"
    - "results/* (not results/) for gitignore carve-out to allow negation of checked_in/"
    - "minimal_config fixture via ScenarioConfig.model_validate with max_ticks (not num_ticks)"

key-files:
  created:
    - ".gitignore"
    - "tests/test_output/__init__.py"
    - "tests/test_output/conftest.py"
    - "tests/test_output/test_csv_writer.py"
  modified: []

key-decisions:
  - "Use results/* instead of results/ in .gitignore — results/ (dir pattern) prevents negation of subdirectories; results/* allows !results/checked_in/ to work"
  - "SimulationConfig uses max_ticks (not num_ticks) — plan template had wrong field name; corrected from source"
  - "strict=False on all xfail marks — imports inside function body prevent collection errors for missing module"

patterns-established:
  - "xfail-inside-function: all csv_writer imports are inside test function bodies so collection succeeds before the module exists"
  - "gitignore-carve-out: results/* + !results/checked_in/ + !results/checked_in/** pattern"

requirements-completed:
  - PER-01
  - PER-02
  - PER-03
  - PER-04
  - PER-05

# Metrics
duration: 3min
completed: 2026-04-15
---

# Phase 14 Plan 01: Test Scaffolding Summary

**Seven xfail pytest stubs establishing the csv_writer acceptance contract, plus .gitignore with results/checked_in/ carve-out and minimal_config/fake_result fixtures**

## Performance

- **Duration:** 3 min
- **Started:** 2026-04-15T10:25:41Z
- **Completed:** 2026-04-15T10:28:51Z
- **Tasks:** 3
- **Files modified:** 4

## Accomplishments
- .gitignore created at repo root with functional results/checked_in/ carve-out (D-01)
- tests/test_output/ package created with empty __init__.py for pytest discovery
- conftest.py providing minimal_config (fully-valid ScenarioConfig) and fake_result (2-tick SimulationResult) fixtures
- Seven contractually-named xfail test stubs covering PER-01..PER-05 — all collect and execute as `xfailed` (exit 0)

## Task Commits

Each task was committed atomically:

1. **Task 1: Create repo-root .gitignore** - `b251083` (chore)
2. **Task 2: Create tests/test_output/ package with conftest** - `8419618` (test)
3. **Task 3: Write seven xfail test stubs** - `9758d58` (test)

## Files Created/Modified
- `.gitignore` - Python/OS hygiene + results/* carve-out with !results/checked_in/ negation
- `tests/test_output/__init__.py` - Empty package marker for pytest discovery
- `tests/test_output/conftest.py` - minimal_config and fake_result shared fixtures
- `tests/test_output/test_csv_writer.py` - Seven xfail stubs: test_writes_three_files, test_snapshots_csv_row_count_matches_ticks, test_cache_hit_skips_engine, test_whitespace_stable_hash, test_force_rerun_bypasses_cache, test_index_csv_append, test_atomic_write_no_partial

## Decisions Made
- Used `results/*` instead of `results/` in .gitignore to enable negation carve-out for results/checked_in/
- Corrected SimulationConfig fixture field from `num_ticks` to `max_ticks` (source-verified)
- All imports placed inside test function bodies so collection succeeds before csv_writer.py exists

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed gitignore carve-out: results/* instead of results/**
- **Found during:** Task 1 (Create .gitignore)
- **Issue:** Plan specified `results/` (directory pattern) but git does not propagate negation through an ignored parent directory. `git check-ignore results/checked_in/baseline/summary.csv` was returning exit 0 (ignored) even with `!results/checked_in/` present.
- **Fix:** Changed `results/` to `results/*` — ignores contents of results/ directory without ignoring the directory itself, allowing negation of checked_in/ to take effect.
- **Files modified:** .gitignore
- **Verification:** `git check-ignore results/foo.csv` → exit 0 (ignored); `git check-ignore results/checked_in/baseline/summary.csv` → exit 1 (NOT ignored)
- **Committed in:** b251083 (Task 1 commit)

**2. [Rule 1 - Bug] Fixed SimulationConfig field name: max_ticks not num_ticks**
- **Found during:** Task 2 (Create conftest.py)
- **Issue:** Plan template used `"simulation": {"num_ticks": 10, ...}` but ScenarioConfig schema uses `max_ticks` (verified in src/flood_evac/config/models.py line 174).
- **Fix:** Used `max_ticks` in the minimal_config fixture.
- **Files modified:** tests/test_output/conftest.py
- **Verification:** `ScenarioConfig.model_validate({...})` succeeds without ValidationError
- **Committed in:** 8419618 (Task 2 commit)

---

**Total deviations:** 2 auto-fixed (2 Rule 1 bugs)
**Impact on plan:** Both fixes necessary for correctness. No scope creep. The gitignore fix is a well-known git behavior (parent directory ignore blocks child negation). The field name fix corrects a typo in the plan template.

## Issues Encountered
- Full pytest suite could not be run (pandas TimeoutError on this machine per RESEARCH.md note) — test_output tests run cleanly as they use stdlib only

## Known Stubs
- `test_writes_three_files`, `test_snapshots_csv_row_count_matches_ticks`, `test_cache_hit_skips_engine`, `test_whitespace_stable_hash`, `test_force_rerun_bypasses_cache`, `test_index_csv_append`, `test_atomic_write_no_partial` — all marked `xfail`. Intentional: Plan 02 implements csv_writer.py and flips these from xfail to passing.

## Next Phase Readiness
- Plan 02 (csv_writer implementation) is fully unblocked: test stubs define the API contract, fixtures are ready
- Plan 03 (runner/CLI wiring) depends on Plan 02 completion
- The seven test names are contractually fixed by VALIDATION.md — do not rename without updating VALIDATION.md

---
*Phase: 14-result-persistence*
*Completed: 2026-04-15*
