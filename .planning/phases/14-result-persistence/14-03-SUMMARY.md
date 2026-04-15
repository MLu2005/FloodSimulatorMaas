---
phase: 14-result-persistence
plan: 03
subsystem: persistence
tags: [csv, cli, argparse, caching, experiment-runner, integration]

# Dependency graph
requires:
  - phase: 14-02
    provides: "flood_evac.output.csv_writer with run_or_load, append_index_row, compute_cache_key"
provides:
  - "ExperimentRunner.__init__ extended with scenario_name, results_dir, force parameters"
  - "ExperimentRunner.run_experiment calls csv_writer.run_or_load + append_index_row per seed"
  - "run_or_load thin wrapper at module level in runner.py (defaults results_dir to Path('results'))"
  - "CLI --force-rerun flag wired through main() -> _run_single/_run_experiment"
  - "_run_single calls run_or_load and appends index row with experiment_id='single'"
  - "_run_experiment passes scenario_name=Path(exp_config.scenario).stem into ExperimentRunner"
  - "test_experiment_runner_writes_index_csv end-to-end integration test (8 total in test_output/)"
affects:
  - 14-04-smoke-validation
  - Phase 15 (per-agent tracking builds on runner.py)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Thin wrapper in runner.py delegates to csv_writer — keeps runner layer decoupled from I/O details"
    - "Lazy import inside seed loop (from flood_evac.output.csv_writer import ...) avoids circular import at module level"
    - "force_rerun flag wired as store_true argparse action; argparse converts --force-rerun to args.force_rerun"

key-files:
  created: []
  modified:
    - "src/flood_evac/experiment/runner.py"
    - "src/flood_evac/__main__.py"
    - "tests/test_output/test_csv_writer.py"
    - "tests/test_experiment/test_runner.py"
    - "tests/test_cli/test_main.py"

key-decisions:
  - "Existing test_runner.py monkeypatches flood_evac.experiment.runner.run_single_simulation; after seed loop changed to call csv_writer._run_or_load, those patches no longer intercept — updated tests to patch flood_evac.output.csv_writer.build_simulation instead"
  - "CLI test assertions updated from mock_run.assert_called_once_with(path) to mock_run.assert_called_once_with(path, force=False) to match new signature"
  - "run_single_simulation free function preserved unchanged — importable for any external consumers"

patterns-established:
  - "runner-layer-wrapper: thin run_or_load in runner.py defaults results_dir so callers outside CLI don't need to specify a path"
  - "experiment_id=single sentinel: single-sim CLI runs write to index.csv with experiment_id='single' per RESEARCH.md Open Question 3"

requirements-completed:
  - PER-04

# Metrics
duration: 14min
completed: 2026-04-15
---

# Phase 14 Plan 03: Runner + CLI Wiring Summary

**ExperimentRunner wired to csv_writer with per-seed index.csv writes; CLI gains --force-rerun flag routing through run_or_load; PER-04 fully delivered with 8/8 output tests passing**

## Performance

- **Duration:** ~14 min
- **Started:** 2026-04-15T11:58:00Z
- **Completed:** 2026-04-15T12:12:35Z
- **Tasks:** 3
- **Files modified:** 5

## Accomplishments

- Extended `ExperimentRunner.__init__` with `scenario_name`, `results_dir`, `force` params
- Added `run_or_load` thin wrapper at module level in runner.py (delegates to csv_writer, defaults results_dir)
- Replaced seed loop `run_single_simulation` call with `csv_writer._run_or_load` + `append_index_row` per seed
- Preserved `run_single_simulation` free function unchanged (backward compat)
- Added `--force-rerun` CLI flag (action=store_true) to `_build_parser`
- Rewrote `_run_single` to call `csv_writer.run_or_load` and append index row with `experiment_id="single"`
- Rewrote `_run_experiment` to pass `scenario_name=Path(exp_config.scenario).stem` into ExperimentRunner
- Added `test_experiment_runner_writes_index_csv` end-to-end integration test (PER-04 coverage)
- All 18 tests across test_output/ + test_cli/ + test_experiment/ pass

## Task Commits

Each task was committed atomically:

1. **Task 1: Wire run_or_load + append_index_row into ExperimentRunner** - `92666bb` (feat)
2. **Task 2: Wire --force-rerun + run_or_load into CLI __main__.py** - `f42d1e8` (feat)
3. **Task 3: Add integration test for runner + index.csv** - `9f93928` (test)

## Files Modified
- `src/flood_evac/experiment/runner.py` - Added Path import, run_or_load wrapper, extended ExperimentRunner.__init__, replaced seed loop with csv_writer calls
- `src/flood_evac/__main__.py` - Added --force-rerun flag, rewrote _run_single and _run_experiment, threaded force through main()
- `tests/test_output/test_csv_writer.py` - New test_experiment_runner_writes_index_csv (8th test)
- `tests/test_experiment/test_runner.py` - Updated 2 tests to patch csv_writer.build_simulation instead of run_single_simulation
- `tests/test_cli/test_main.py` - Updated 2 dispatch assertion calls to include force=False keyword arg

## Decisions Made

- Updated `test_runner.py` monkeypatches from `run_single_simulation` to `csv_writer.build_simulation`: after the seed loop was changed to call `csv_writer._run_or_load`, the old `run_single_simulation` patches no longer intercepted anything — the tests would have silently passed with real engine calls or failed on missing parquet files. Updated patches to target the real interception point.
- CLI test assertions updated to include `force=False` keyword arg since `main()` now explicitly passes `force=args.force_rerun` to both dispatch functions.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] test_runner.py monkeypatches became ineffective after seed-loop change**
- **Found during:** Task 1 (verifying existing tests still pass after implementation)
- **Issue:** Two tests in test_runner.py patched `flood_evac.experiment.runner.run_single_simulation`. After the seed loop was changed to call `csv_writer._run_or_load` (which calls `build_simulation` at module level), the patched `run_single_simulation` was never called. Tests would fail because the real engine would try to load non-existent parquet files.
- **Fix:** Updated both tests to pass `results_dir=tmp_path` and monkeypatch `flood_evac.output.csv_writer.build_simulation` instead (the actual interception point).
- **Files modified:** tests/test_experiment/test_runner.py
- **Commit:** 92666bb (Task 1)

**2. [Rule 1 - Bug] CLI dispatch tests used positional-only assertion after signature gained force= kwarg**
- **Found during:** Task 2 (running pytest tests/test_cli/ after adding --force-rerun)
- **Issue:** `mock_run.assert_called_once_with(str(scenario))` fails because `main()` now calls `_run_single(args.config, force=args.force_rerun)` — the assertion doesn't match the actual call signature.
- **Fix:** Updated both dispatch tests to `assert_called_once_with(str(path), force=False)`.
- **Files modified:** tests/test_cli/test_main.py
- **Commit:** f42d1e8 (Task 2)

---

**Total deviations:** 2 auto-fixed (Rule 1 bugs — plan's implementation changes made existing test intercept points obsolete)

## Known Stubs

None — all tests pass with real logic. No placeholder values.

## Next Phase Readiness

- Plan 04 (smoke validation) can run `python -m flood_evac --config scenarios/maastricht_baseline.yaml` and verify files are created in `results/`
- Per-run directories: `results/{scenario}__seed{N}__{hash}/` with summary.csv, snapshots.csv, meta.json
- index.csv: `results/index.csv` with one row per seed per experiment/single run
- `--force-rerun` flag available to bypass cache in smoke tests

---
*Phase: 14-result-persistence*
*Completed: 2026-04-15*
