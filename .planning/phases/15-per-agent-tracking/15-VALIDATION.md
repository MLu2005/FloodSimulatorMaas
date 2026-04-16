---
phase: 15
slug: per-agent-tracking
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-04-16
---

# Phase 15 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | `pyproject.toml` — `pythonpath = ["src"]`, `testpaths = ["tests"]` |
| **Quick run command** | `.venv/bin/pytest tests/test_models/ tests/test_engine/ tests/test_output/ -x -q` |
| **Full suite command** | `.venv/bin/pytest -x -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `.venv/bin/pytest tests/test_models/ tests/test_engine/ tests/test_output/ -x -q`
- **After every plan wave:** Run `.venv/bin/pytest -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 15-01-T1 | 01 | 0 | TRK-01, TRK-02 | unit | `.venv/bin/pytest tests/test_models/ -x -q` | ❌ W0 | ⬜ pending |
| 15-01-T2 | 01 | 0 | TRK-01 | unit | `.venv/bin/pytest tests/test_engine/test_movement.py -x -q -k "arrival_tick"` | ❌ W0 | ⬜ pending |
| 15-01-T3 | 01 | 0 | TRK-02, TRK-04 | unit | `.venv/bin/pytest tests/test_engine/test_metrics.py -x -q -k "per_agent or mean_travel_time"` | ❌ W0 | ⬜ pending |
| 15-01-T4 | 01 | 0 | TRK-03 | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py -x -q -k "agents_csv"` | ❌ W0 | ⬜ pending |
| 15-02-T1 | 02 | 1 | TRK-01, TRK-02 | unit | `.venv/bin/pytest tests/test_models/ -x -q` | ✅ | ⬜ pending |
| 15-02-T2 | 02 | 1 | TRK-01 | integration | `.venv/bin/pytest tests/test_engine/test_movement.py -x -q -k "arrival_tick"` | ✅ | ⬜ pending |
| 15-02-T3 | 02 | 1 | TRK-02, TRK-04 | integration | `.venv/bin/pytest tests/test_engine/test_metrics.py -x -q -k "per_agent or mean_travel_time"` | ✅ | ⬜ pending |
| 15-03-T1 | 03 | 2 | TRK-03 | integration | `.venv/bin/pytest tests/test_output/test_csv_writer.py -x -q -k "agents_csv"` | ✅ | ⬜ pending |
| 15-03-T2 | 03 | 2 | TRK-03 | integration | `.venv/bin/pytest tests/test_output/ -x -q` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_models/test_agent_result.py` — stubs for TRK-01 (`Agent.arrival_tick`), TRK-02 (`AgentResult` dataclass shape)
- [ ] `tests/test_engine/test_movement.py` additions — stubs for TRK-01 (arrival_tick recorded on EVACUATED)
- [ ] `tests/test_engine/test_metrics.py` additions — stubs for TRK-02 (`per_agent` list), TRK-04 (`mean_travel_time` real)
- [ ] `tests/test_output/test_csv_writer.py` additions — stubs for TRK-03 (agents.csv write + load + v1 compat)

*Existing infrastructure (conftest.py fixtures, test runner) in place from Phase 14.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| None | — | — | — |

*All phase behaviors have automated verification.*

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
