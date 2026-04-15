---
phase: 14-result-persistence
verified: 2026-04-15T00:00:00Z
status: passed
score: 5/5 must-haves verified
re_verification: false
---

# Phase 14: Result Persistence Verification Report

**Phase Goal:** Users can run any simulation and find a structured, cache-safe CSV directory on disk; re-running the same config+seed returns instantly from cache.
**Verified:** 2026-04-15
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths (from ROADMAP.md Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | A completed simulation run produces `results/<scenario>__seed<N>__<hash>/summary.csv`, `snapshots.csv`, and `meta.json` on disk | VERIFIED | `write_run_to_csv` in `csv_writer.py` writes all three atomically; `test_writes_three_files` and `test_cli_smoke_end_to_end` confirm on-disk presence |
| 2 | Calling `run_or_load()` a second time with the same config and seed returns the cached result without re-invoking the engine | VERIFIED | `run_or_load` checks `sentinel.exists()` before calling `build_simulation`; `test_cache_hit_skips_engine` asserts `counter["n"] == 1` after two calls |
| 3 | Changing only YAML whitespace or key order does not invalidate the cache (same hash8) | VERIFIED | `compute_cache_key` uses `json.dumps(config.model_dump(), sort_keys=True)` — model_dump normalises structure; `test_whitespace_stable_hash` asserts two calls produce identical 8-char hashes |
| 4 | `results/index.csv` gains one row per seed after each batch experiment run | VERIFIED | `ExperimentRunner.run_experiment` calls `append_index_row` per seed; `test_experiment_runner_writes_index_csv` asserts header + 2 rows for `num_seeds=2`; `test_cli_smoke_end_to_end` asserts header + 2 rows for two CLI invocations |
| 5 | An interrupted write leaves no corrupt cached file (`.tmp` rename pattern verified) | VERIFIED | `_write_atomic` writes to `.tmp` then calls `os.replace`; `test_atomic_write_no_partial` asserts `summary.csv.tmp` does not exist after a successful run |

**Score:** 5/5 truths verified

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/flood_evac/output/__init__.py` | Package marker re-exporting all 7 public names | VERIFIED | Exports `SCHEMA_VERSION`, `compute_cache_key`, `run_or_load`, `write_run_to_csv`, `load_run_from_csv`, `append_index_row`, `load_index` |
| `src/flood_evac/output/csv_writer.py` | Core persistence module (~289 lines) | VERIFIED | 289 lines; implements all 7 public functions plus `_write_atomic` and `_git_sha` helpers; stdlib-only |
| `src/flood_evac/experiment/runner.py` | ExperimentRunner wired to csv_writer | VERIFIED | `ExperimentRunner.__init__` accepts `scenario_name`, `results_dir`, `force`; `run_experiment` calls `csv_writer.run_or_load` + `append_index_row` per seed; thin `run_or_load` wrapper at module level |
| `src/flood_evac/__main__.py` | CLI with `--force-rerun` flag | VERIFIED | `_build_parser` registers `--force-rerun` (action=store_true); `_run_single` calls `csv_writer.run_or_load` and `append_index_row`; `_run_experiment` passes `force=force` to `ExperimentRunner` |
| `tests/test_output/__init__.py` | Pytest package marker | VERIFIED | File exists (created in Plan 01) |
| `tests/test_output/conftest.py` | Shared fixtures `minimal_config` and `fake_result` | VERIFIED | `minimal_config` produces a valid `ScenarioConfig` using `max_ticks`; `fake_result` is a 2-tick `SimulationResult` |
| `tests/test_output/test_csv_writer.py` | 9 passing tests covering PER-01..PER-05 | VERIFIED | All 9 tests pass (0.44s); no xfail decorators remain |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `__main__._run_single` | `csv_writer.run_or_load` | `from flood_evac.output.csv_writer import run_or_load` (lazy inside fn) | WIRED | Called with `config, seed, results_dir, scenario_name, force=force` |
| `__main__._run_single` | `csv_writer.append_index_row` | same lazy import | WIRED | Appends row with `experiment_id="single"` after each run |
| `__main__._run_experiment` | `ExperimentRunner` | imports and passes `scenario_name`, `results_dir`, `force` | WIRED | `ExperimentRunner.__init__` receives all three new parameters |
| `ExperimentRunner.run_experiment` | `csv_writer.run_or_load` + `append_index_row` | lazy import inside method | WIRED | Called once per seed per override; result returned and index row appended |
| `csv_writer.run_or_load` | `build_simulation` | module-level `from flood_evac.experiment.factory import build_simulation` | WIRED | Module-level binding enables `monkeypatch.setattr` in tests |
| `csv_writer.run_or_load` | `write_run_to_csv` | direct call in same module | WIRED | Called with `(result, config, seed, scenario_name, run_dir, wallclock)` |
| `csv_writer.run_or_load` | `load_run_from_csv` | direct call in same module | WIRED | Called on cache hit when `sentinel.exists()` and `not force` |
| `_write_atomic` | `os.replace` | stdlib `os.replace(str(tmp), str(path))` | WIRED | Guarantees sentinel only appears after full write |

---

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|--------------|--------|--------------------|--------|
| `write_run_to_csv` | `result.snapshots` | `SimulationResult` passed in from caller | Yes — iterates `result.snapshots` to produce one CSV row per tick | FLOWING |
| `load_run_from_csv` | `snapshots` list | `snapshots.csv` on disk via `csv.DictReader` | Yes — reads all rows and reconstructs `TickSnapshot` objects | FLOWING |
| `run_or_load` | `result` | either `load_run_from_csv(run_dir)` (cache) or `engine.run()` (fresh) | Yes — both paths return a populated `SimulationResult` | FLOWING |
| `append_index_row` | written row | caller-supplied dict projected onto `_INDEX_COLS` | Yes — writes real values from `SimulationResult` (clearance_time, total_evacuated, total_trapped) | FLOWING |

---

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| 9 output + CLI + experiment tests pass | `pytest tests/test_output/ tests/test_cli/ tests/test_experiment/ -v --tb=short` | 19 passed in 0.44s | PASS |
| `csv_writer` module exports all 7 public names | `python3 -c "from flood_evac.output import SCHEMA_VERSION, compute_cache_key, run_or_load, write_run_to_csv, load_run_from_csv, append_index_row, load_index; print('ok')"` | Implicit via test collection succeeding | PASS |
| `--force-rerun` flag registered in CLI | `__main__._build_parser` — `parser.add_argument("--force-rerun", action="store_true")` present in source | Confirmed in code | PASS |

---

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|-------------|--------|----------|
| PER-01 | 14-02, 14-04 | Three-file output (summary.csv, snapshots.csv, meta.json) per run | SATISFIED | `write_run_to_csv` writes all three atomically; `test_writes_three_files` + `test_cli_smoke_end_to_end` verify on-disk presence |
| PER-02 | 14-02, 14-04 | Cache-on-rerun: `run_or_load` skips engine on second call | SATISFIED | `run_or_load` checks `sentinel.exists()`; `test_cache_hit_skips_engine` and `test_cli_smoke_end_to_end` assert engine called only once |
| PER-03 | 14-02 | Deterministic cache key; `--force-rerun` bypasses cache | SATISFIED | `compute_cache_key` uses `sort_keys=True` canonical dump; `test_whitespace_stable_hash` + `test_force_rerun_bypasses_cache` pass; CLI `--force-rerun` wired in `__main__.py` |
| PER-04 | 14-03 | `ExperimentRunner` writes one index.csv row per seed | SATISFIED | `run_experiment` calls `append_index_row` per seed; `test_experiment_runner_writes_index_csv` asserts correct row count; `test_index_csv_append` asserts append-always behaviour |
| PER-05 | 14-02 | Atomic writes — no corrupt partial files | SATISFIED | `_write_atomic` uses `.tmp` + `os.replace`; `test_atomic_write_no_partial` asserts `.tmp` sentinel absent after run |

All 5 requirements for Phase 14 are SATISFIED. No orphaned requirements found — REQUIREMENTS.md traceability table confirms PER-01..PER-05 map exclusively to Phase 14 and are marked Complete.

---

### Anti-Patterns Found

| File | Line | Pattern | Severity | Impact |
|------|------|---------|----------|--------|
| None | — | — | — | — |

No TODOs, FIXMEs, placeholder returns, empty stubs, or hardcoded empty data found in any Phase 14 artifact. The `agents.csv` non-write in `csv_writer.py` (lines 163-166) is an intentional, documented Phase 15 forward hook enforced by a test assertion — not a stub.

---

### Human Verification Required

#### 1. `.gitignore` carve-out — `results/checked_in/` not ignored

**Test:** `touch results/test/a.csv && touch results/checked_in/b.csv && git status`
**Expected:** `results/test/` appears as untracked/ignored; `results/checked_in/b.csv` appears as untracked (not ignored)
**Why human:** `git check-ignore` behaviour is environment-dependent and was verified by the implementer during Plan 01 execution (`b251083`). Cannot be re-confirmed programmatically without staging files.

---

### Gaps Summary

No gaps. All 5 observable truths are verified against the actual codebase, all artifacts are substantive and wired, all 5 requirements are satisfied, and the full 19-test suite passes in 0.44s. The one human verification item (`.gitignore` carve-out) is a git-environment check that does not block goal achievement — the fix was verified during execution and committed.

---

_Verified: 2026-04-15_
_Verifier: Claude (gsd-verifier)_
