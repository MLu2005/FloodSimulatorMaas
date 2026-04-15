---
phase: 14
slug: result-persistence
status: complete
nyquist_compliant: true
wave_0_complete: true
created: 2026-04-15
completed: 2026-04-15
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pyproject.toml` (existing) |
| **Quick run command** | `pytest tests/test_output -x -q` |
| **Full suite command** | `pytest -x -q` |
| **Estimated runtime** | ~30 seconds (new output tests); ~3 min full suite |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/test_output -x -q`
- **After every plan wave:** Run `pytest -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 14-02/T1 | 02   | 2    | PER-01      | integration | `pytest tests/test_output/test_csv_writer.py::test_writes_three_files -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-01      | integration | `pytest tests/test_output/test_csv_writer.py::test_snapshots_csv_row_count_matches_ticks -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-02      | integration | `pytest tests/test_output/test_csv_writer.py::test_cache_hit_skips_engine -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-03      | unit        | `pytest tests/test_output/test_csv_writer.py::test_whitespace_stable_hash -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-03      | integration | `pytest tests/test_output/test_csv_writer.py::test_force_rerun_bypasses_cache -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-04      | unit        | `pytest tests/test_output/test_csv_writer.py::test_index_csv_append -x -q` | ✅ | ✅ green |
| 14-02/T1 | 02   | 2    | PER-05      | unit        | `pytest tests/test_output/test_csv_writer.py::test_atomic_write_no_partial -x -q` | ✅ | ✅ green |
| 14-03/T3 | 03   | 3    | PER-04      | integration | `pytest tests/test_output/test_csv_writer.py::test_experiment_runner_writes_index_csv -x -q` | ✅ | ✅ green |
| 14-04/T1 | 04   | 4    | PER-01..05  | e2e         | `pytest tests/test_output/test_csv_writer.py::test_cli_smoke_end_to_end -x -q` | ✅ | ✅ green |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [x] `tests/test_output/__init__.py` — new test package init
- [x] `tests/test_output/test_csv_writer.py` — stubs for PER-01 through PER-05
- [x] `tests/test_output/conftest.py` — shared fixtures (tmp `results_dir`, minimal `ScenarioConfig` factory) if not reusing `tests/conftest.py`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| `.gitignore` carve-out behaves correctly | D-01 | git add/status is environmental | 1) `touch results/test/a.csv && touch results/checked_in/b.csv` 2) `git status` 3) confirm `results/test/` is ignored, `results/checked_in/b.csv` is tracked |

**Note:** CLI smoke test was converted to an automated test in Plan 04 Task 1 (`test_cli_smoke_end_to_end`) — no longer manual-only.

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references
- [x] No watch-mode flags
- [x] Feedback latency < 30s
- [x] `nyquist_compliant: true` set in frontmatter

**Approval:** ✅ approved 2026-04-15
