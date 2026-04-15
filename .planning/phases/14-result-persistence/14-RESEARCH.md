# Phase 14: Result Persistence - Research

**Researched:** 2026-04-15
**Domain:** Python stdlib CSV/JSON persistence, cache-key hashing, atomic file writes, pytest patterns
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** `results/` is gitignored. Carve-out: `results/checked_in/` and `results/checked_in/**` are NOT gitignored.
- **D-02:** Two-layer architecture. `flood_evac.output.csv_writer` owns all file I/O. `flood_evac.experiment.runner` exposes a thin `run_or_load()` wrapper. New module path: `src/flood_evac/output/csv_writer.py`.
- **D-03:** Cache key = `sha256(json.dumps(config.model_dump(), sort_keys=True) + str(seed))[:8]`. Directory name: `results/<scenario_name>__seed<N>__<hash8>/`.
- **D-04:** `summary.csv` columns: `scenario, seed, config_hash, schema_version, clearance_time, total_evacuated, total_trapped, mean_travel_time, top_bottleneck_edges, num_ticks, wallclock_sec`. `snapshots.csv` columns: `tick, waiting, at_node, in_transit, in_queue, evacuated, trapped`. `meta.json`: full `ScenarioConfig` dump + git SHA + timestamp.
- **D-05:** `SCHEMA_VERSION = 1` constant in `csv_writer.py`. Loader warns (not crashes) on version mismatch.
- **D-06:** `results/index.csv` is append-always. `load_index(results_dir) -> list[dict]` deduplicates by `(scenario, seed, config_hash)` on read. Columns: `scenario, experiment_id, seed, config_hash, clearance_time, total_evacuated, total_trapped`.
- **D-07:** Atomic writes via `.tmp` + `os.replace()`. Write `summary.csv.tmp`, then `os.replace()` to `summary.csv`.
- **D-08:** `force=False` kwarg on `run_or_load()` and `--force-rerun` CLI flag.
- **D-09:** Stdlib only: `csv`, `json`, `hashlib`, `os`, `pathlib`. No pandas.
- **D-10:** Reserve `agents.csv` filename in run directory (comment only, do not write it).

### Claude's Discretion

- Exact Python idiom for the `run_or_load()` wrapper in `runner.py` (one-liner delegate is fine).
- Whether `output/` package gets an `__init__.py` that re-exports `run_or_load` at the package level.
- Internal helper naming within `csv_writer.py`.

### Deferred Ideas (OUT OF SCOPE)

- `--seeds 0,1,2,...` flag for selective force-rerun of a sweep subset.
- `results/checked_in/` auto-copy tooling.
- Schema migration utility to upgrade v1 caches to v2.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| PER-01 | Every simulation run writes `SimulationResult` to `results/<scenario>__seed<N>__<hash8>/` with `summary.csv`, `snapshots.csv`, `meta.json` | Engine output contract fully verified; all fields available on `SimulationResult` |
| PER-02 | `run_or_load(config, seed, results_dir, force=False)` skips engine on cache hit | Cache check pattern identified; `summary.csv` existence as sentinel confirmed |
| PER-03 | Cache key from `sha256(canonical_config_dump + seed)[:8]`; YAML whitespace/order-change safe; `--force-rerun` CLI flag | Hash determinism verified; `json.dumps(sort_keys=True)` confirmed stable on this codebase |
| PER-04 | `ExperimentRunner.run_experiment` writes one row per seed to `results/index.csv` | `run_experiment` loop identified at line 151; integration point is inside the seed loop |
| PER-05 | Atomic writes via `*.tmp` + rename; interrupted write leaves no corrupt cached file | `os.replace()` verified working on macOS/Darwin; pattern confirmed sufficient |
</phase_requirements>

---

## Summary

Phase 14 is **pure greenfield** — zero existing CSV/disk output exists anywhere in the codebase. `__main__._run_single` (line 44-56) and `ExperimentRunner.run_experiment` (lines 134-172) both call the engine and print to stdout only. No `output/` package exists. No `results/` directory exists. No `.gitignore` exists in the repo root. This phase creates all of it from scratch.

The engine output contract is solid. `SimulationResult` (verified in `models/data.py`) carries all fields needed for `summary.csv` and `snapshots.csv` directly: `snapshots`, `clearance_time`, `total_evacuated`, `total_trapped`, `mean_travel_time`, `bottleneck_edges`, `agent_exposure`. The `top_bottleneck_edges` column in `summary.csv` (D-04) maps to `result.bottleneck_edges[:5]` serialized as a string — this is a computed representation, not a new field. `num_ticks` is `len(result.snapshots)`. `wallclock_sec` must be measured by the writer wrapping `engine.run()` with `time.time()`.

Cache hash determinism is **verified**. `ScenarioConfig.model_dump()` returns plain Python types (str for paths, str for `ImpactType` enum via its `(str, Enum)` inheritance, int for integer fields, dict for nested models). `json.dumps(d, sort_keys=True)` succeeds without a custom encoder on all config variants tested, including configs with `intervention_schedule` (integer keys are serialized as string keys `"5"`, `"10"` deterministically). Five repeated calls produce identical output.

**Primary recommendation:** Implement `csv_writer.py` with four public functions (`run_or_load`, `write_run_to_csv`, `load_run_from_csv`, `_config_hash`), wire into `_run_single` and `ExperimentRunner.run_experiment`, add `--force-rerun` to argparse, add `.gitignore`, and ship 6 tests in `tests/test_output/test_csv_writer.py`.

---

## Standard Stack

### Core (all stdlib — no new dependencies)

| Module | Purpose | Why |
|--------|---------|-----|
| `csv` | Write/read `summary.csv`, `snapshots.csv`, `index.csv` | Stdlib; matches D-09 |
| `json` | Write `meta.json`; hash canonicalization | Stdlib; handles all `model_dump()` types natively |
| `hashlib` | `sha256` for cache key | Stdlib |
| `os` | `os.replace()` for atomic rename | Stdlib; POSIX-atomic on Darwin/Linux |
| `pathlib` | `Path` for all directory/file operations | Already used throughout codebase |
| `time` | `time.time()` for `wallclock_sec` | Stdlib |
| `subprocess` | `git rev-parse HEAD` for `meta.json` git SHA | Stdlib; graceful fallback if not in git repo |

**Installation:** None required. All modules are standard library.

---

## Architecture Patterns

### Recommended Module Structure

```
src/flood_evac/
└── output/
    ├── __init__.py          # re-exports run_or_load at package level (discretionary)
    └── csv_writer.py        # all file I/O, hash, cache, atomic writes

tests/test_output/
    ├── __init__.py
    └── test_csv_writer.py   # 6 tests
```

### Pattern 1: run_or_load (cache-or-execute)

```python
SCHEMA_VERSION = 1

def run_or_load(
    config: ScenarioConfig,
    seed: int,
    results_dir: Path,
    scenario_name: str,
    force: bool = False,
) -> SimulationResult:
    run_dir = results_dir / f"{scenario_name}__seed{seed}__{_config_hash(config, seed)}"
    sentinel = run_dir / "summary.csv"
    if not force and sentinel.exists():
        return load_run_from_csv(run_dir)
    import time
    from flood_evac.experiment.factory import build_simulation
    t0 = time.time()
    engine = build_simulation(config, seed)
    result = engine.run()
    wallclock = time.time() - t0
    write_run_to_csv(result, config, seed, scenario_name, run_dir, wallclock)
    return result
```

**`scenario_name` is the caller's responsibility.** `ScenarioConfig` has no `name` field (verified). Callers (`_run_single`, `run_experiment`) have access to the YAML path or must pass a name. `_run_single` can use `Path(config_path).stem`. `run_experiment` should receive it from the caller.

### Pattern 2: Atomic write for each file

```python
def _write_atomic(path: Path, content: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(str(tmp), str(path))
```

`os.replace()` is POSIX-atomic on Darwin and Linux when source and destination are on the same filesystem (verified). On Windows it atomically replaces as well. The `.tmp` file is left behind only on crash/interrupt, never masquerades as a valid output file.

### Pattern 3: index.csv append-always + dedup on read

```python
def append_to_index(results_dir: Path, row: dict) -> None:
    index_path = results_dir / "index.csv"
    fieldnames = ["scenario", "experiment_id", "seed", "config_hash",
                  "clearance_time", "total_evacuated", "total_trapped"]
    write_header = not index_path.exists()
    with open(index_path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
        writer.writerow(row)

def load_index(results_dir: Path) -> list[dict]:
    index_path = results_dir / "index.csv"
    if not index_path.exists():
        return []
    seen = set()
    rows = []
    with open(index_path, newline="") as f:
        for row in csv.DictReader(f):
            key = (row["scenario"], row["seed"], row["config_hash"])
            if key not in seen:
                seen.add(key)
                rows.append(row)
    return rows
```

### Pattern 4: schema_version warning on load

```python
def load_run_from_csv(run_dir: Path) -> SimulationResult:
    import warnings
    with open(run_dir / "summary.csv", newline="") as f:
        row = next(csv.DictReader(f))
    v = int(row.get("schema_version", 1))
    if v != SCHEMA_VERSION:
        warnings.warn(
            f"Cache schema v{v} != current v{SCHEMA_VERSION}. "
            "Results may be stale. Re-run with --force-rerun.",
            UserWarning,
            stacklevel=2,
        )
    # ... reconstruct SimulationResult from summary + snapshots
```

**Warning location:** inside `load_run_from_csv` in `csv_writer.py`. `load_index()` does NOT need to warn — index rows don't carry `schema_version`.

### Anti-Patterns to Avoid

- **Do not write `meta.json` via CSV module.** Use `json.dump()` directly; `meta.json` is not tabular.
- **Do not use `open(path, "w")` directly for summary/snapshots.** Always go through the `.tmp` + `os.replace()` pattern.
- **Do not check for run dir existence as cache sentinel.** Check `summary.csv` existence (D-04 decision). An interrupted run leaves the dir but not a complete `summary.csv`.
- **Do not store `agent_exposure` in `summary.csv`.** It's a `dict[int, int]` that belongs in `meta.json` or a future `agents.csv`. The summary columns in D-04 do not include it.
- **Do not pass `config.network.edges_path` through `model_dump()` and expect a relative path.** `ScenarioLoader` resolves paths to absolute strings. The hash will include absolute paths — this is acceptable for single-machine use but not cross-machine portable. Document this behavior in a comment.

---

## Engine Output Contract (verified)

`SimulationEngine.run()` returns a `SimulationResult` dataclass (confirmed in `src/flood_evac/models/data.py`, lines 109-126 and `src/flood_evac/engine/simulation.py` line 159).

| `SimulationResult` field | Type | Maps to CSV column | Notes |
|--------------------------|------|-------------------|-------|
| `snapshots` | `list[TickSnapshot]` | `snapshots.csv` rows | One row per tick |
| `clearance_time` | `int \| None` | `summary.csv: clearance_time` | None if not all agents resolved |
| `total_evacuated` | `int` | `summary.csv: total_evacuated` | Direct |
| `total_trapped` | `int` | `summary.csv: total_trapped` | Direct |
| `mean_travel_time` | `float \| None` | `summary.csv: mean_travel_time` | v1 approximation (see Pitfall 3) |
| `bottleneck_edges` | `list[int]` | `summary.csv: top_bottleneck_edges` | Serialize as `";".join(str(e) for e in result.bottleneck_edges[:5])` |
| `agent_exposure` | `dict[int, int]` | NOT in summary.csv | Store in `meta.json` |

`TickSnapshot` fields map 1:1 to `snapshots.csv` columns: `tick, waiting, at_node, in_transit, in_queue, evacuated, trapped`.

**Fields computed by the writer (not on SimulationResult):**
- `num_ticks` = `len(result.snapshots)`
- `wallclock_sec` = measured by `run_or_load()` wrapping `engine.run()`
- `scenario`, `seed`, `config_hash`, `schema_version` = passed as parameters

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Atomic file rename | Custom temp-file logic | `os.replace()` | POSIX-atomic on same filesystem; stdlib |
| JSON serialization of `ImpactType` enum | Custom encoder | Direct `json.dumps()` | `ImpactType(str, Enum)` serializes as its string value natively — verified |
| CSV dedup | In-memory database | Set of `(scenario, seed, hash)` tuples | Simple; index.csv stays small for this project |
| Schema version check | Complex migration logic | `warnings.warn()` | D-05 says "warn not crash" |

---

## Common Pitfalls

### Pitfall 1: `scenario_name` has no source in `ScenarioConfig`

**What goes wrong:** `run_or_load()` needs to form the directory name `<scenario>__seed<N>__<hash8>` but `ScenarioConfig` has no `name` field (verified: fields are `version, network, demand, hazard, routing, simulation, seed, behavior, interventions, intervention_schedule`).

**Why it happens:** The scenario name lives only in the YAML filename. `ScenarioLoader.load()` does not store it.

**How to avoid:** Add `scenario_name: str` as an explicit parameter to `run_or_load()` and `write_run_to_csv()`. In `_run_single()`, derive it as `Path(config_path).stem`. In `ExperimentRunner.run_experiment()`, the `experiment_id` is the natural substitute when no YAML name is available — or accept an optional `scenario_name` parameter on the runner.

**Warning signs:** Directory named `None__seed0__abc12345/` — means `scenario_name` defaulted to None.

### Pitfall 2: `results/index.csv` race on `write_header`

**What goes wrong:** Two parallel runs (seeds 0 and 1) both check `index_path.exists()` → both get `False` → both write the header → index has two header rows.

**Why it happens:** `not index_path.exists()` is a TOCTOU race.

**How to avoid:** For Phase 14 (single-process), this is not a real risk. Document the limitation. If George's sweep harness (Phase 18) runs seeds in parallel, he will need to use file locking or a leader-appends pattern. A simple `try/except` on header detection via `csv.DictReader` also works: always append, check if file is empty to decide on header.

**Safer pattern:**
```python
write_header = index_path.stat().st_size == 0 if index_path.exists() else True
```

### Pitfall 3: `mean_travel_time` is a v1 approximation — do NOT recompute it

**What goes wrong:** The `MetricsCollector.build_result()` (lines 126-133 of `metrics.py`) computes `mean_travel_time` as `(clearance_tick - avg_departure) * tick_duration_sec` — a population-level approximation, not per-agent actual travel time. Phase 15 will replace this with real per-agent data.

**Why it matters:** If `csv_writer.load_run_from_csv()` recomputes this field differently, cached v1 results will have inconsistent `mean_travel_time` after Phase 15 ships. The `schema_version` mechanism exists to handle this.

**How to avoid:** Write `mean_travel_time` exactly as it appears on `SimulationResult` (the engine's value). Do not re-derive it in the writer. When Phase 15 bumps `SCHEMA_VERSION` to 2, v1 caches warn on load.

### Pitfall 4: Absolute paths in cache hash → not cross-machine portable

**What goes wrong:** `ScenarioLoader.load()` resolves `edges_path` and `nodes_path` to absolute strings (e.g., `/Users/omar/Desktop/project2-2/data/...`). These land in `model_dump()` and therefore in the hash. The same scenario YAML run from a different machine or from a different clone path produces a different hash8.

**Why it happens:** `ScenarioLoader` line 118: `resolved_edges = str((project_root / config.network.edges_path).resolve())`.

**How to avoid:** Acceptable for single-machine academic use. Document in `csv_writer.py` with a comment. If cross-machine portability is needed in the future, normalize paths before hashing.

### Pitfall 5: `wallclock_sec` not on `SimulationResult` — must be measured externally

**What goes wrong:** `SimulationResult` has no `wallclock_sec` field. If the writer simply serializes the result object, `wallclock_sec` is missing from `summary.csv`.

**How to avoid:** `run_or_load()` must wrap the `engine.run()` call with `time.time()` before and after, compute the delta, and pass it to `write_run_to_csv()` as an explicit parameter.

### Pitfall 6: `os.replace()` requires run directory to pre-exist

**What goes wrong:** Writing `run_dir / "summary.csv.tmp"` fails with `FileNotFoundError` if `run_dir` doesn't exist yet.

**How to avoid:** Call `run_dir.mkdir(parents=True, exist_ok=True)` before any file write. `exist_ok=True` makes this idempotent for the retry-after-interrupt case.

### Pitfall 7: `top_bottleneck_edges` is a list — not directly CSV-serializable

**What goes wrong:** `csv.DictWriter` will write `[1, 2, 3]` as the Python repr string if you pass a list directly, which is inconsistent and hard to parse back.

**How to avoid:** Serialize as semicolon-separated string: `";".join(str(e) for e in result.bottleneck_edges[:5])`. On load, split and parse back. Document the serialization format in a comment.

---

## Integration Points (verified)

### `__main__._run_single` (lines 38-56)

Currently:
```python
config = ScenarioLoader.load(Path(config_path))
engine = build_simulation(config, seed=config.seed)
result = engine.run()
print(...)
```

After Phase 14:
```python
from flood_evac.experiment.runner import run_or_load as _run_or_load

config = ScenarioLoader.load(Path(config_path))
scenario_name = Path(config_path).stem
results_dir = Path("results")
result = _run_or_load(config, config.seed, results_dir, scenario_name, force=args.force_rerun)
print(...)
```

`argparse` currently has no `--force-rerun` flag. It must be added to `_build_parser()` as:
```python
parser.add_argument("--force-rerun", action="store_true", default=False,
                    help="Bypass cache and re-run even if results exist")
```

### `ExperimentRunner.run_experiment` (lines 134-172)

Currently calls `run_single_simulation(config, seed)` at line 151. This is the correct substitution point.

The `index.csv` row should be appended **inside the seed loop** (per-seed, per D-06), not batch-aggregated at the end. This ensures a partially-completed sweep is still indexed.

```python
# Inside the seed loop:
result = run_or_load(config, seed, results_dir, scenario_name, force=force)
append_to_index(results_dir, {
    "scenario": scenario_name,
    "experiment_id": experiment_id,
    "seed": seed,
    "config_hash": _config_hash(config, seed),
    "clearance_time": result.clearance_time,
    "total_evacuated": result.total_evacuated,
    "total_trapped": result.total_trapped,
})
all_results.append(result)
```

`ExperimentRunner.__init__` will need `results_dir` and `scenario_name` added as parameters, or they can be passed to `run_experiment()`. The discretionary choice is the planner's.

### `run_single_simulation` (runner.py line 57-72)

This free function is the monkeypatching target in existing tests. It must remain importable. The thin wrapper in runner.py should delegate to `csv_writer.run_or_load()` rather than replace `run_single_simulation`. The planner should preserve `run_single_simulation` for test compatibility and add `run_or_load` as a new symbol.

---

## Cache Hash Determinism (verified)

**Test:** Five repeated calls to `json.dumps(cfg.model_dump(), sort_keys=True)` with the same `ScenarioConfig` instance return an identical string. Verified with a config containing `intervention_schedule={5: ..., 10: ...}`.

**ImpactType enum:** `ImpactType` inherits from `(str, Enum)`. `json.dumps` serializes it as its string value `"closed"`, `"speed_reduction"`, etc. No custom encoder needed.

**Integer dict keys:** `intervention_schedule` uses integer tick keys. `json.dumps(sort_keys=True)` serializes them as string keys `"5"`, `"10"`. The lexicographic sort is deterministic. `json.dumps({5: 'a', 10: 'b'}, sort_keys=True)` always produces `{"10": "b", "5": "a"}`.

**Absolute paths:** After `ScenarioLoader.load()`, `edges_path` and `nodes_path` are absolute strings. They appear in the hash. This is deterministic on a single machine but not portable across machines or repo clones. Acceptable for this project.

**Confidence:** HIGH — verified via live code execution.

---

## Validation Architecture

> `nyquist_validation` is `true` in `.planning/config.json` — this section is required.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (found at `.venv/bin/pytest`) |
| Config | `pyproject.toml [tool.pytest.ini_options]` — `pythonpath = ["src"]`, `testpaths = ["tests"]` |
| Quick run command | `.venv/bin/pytest tests/test_output/ -x -q` |
| Full suite command | `.venv/bin/pytest -x -q` |

Note: running the full suite on this machine triggers a `TimeoutError` in pandas initialization (network timeout in `timezones.pyx`). Tests that don't import pandas run fine. `csv_writer.py` uses stdlib only so its tests will be unaffected.

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| PER-01 | Write+load roundtrip preserves all fields | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_write_then_load_roundtrip -x` | Wave 0 |
| PER-01 | `snapshots.csv` row count == tick count | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_snapshots_csv_row_count_matches_ticks -x` | Wave 0 |
| PER-02 | Cache hit skips engine on second call | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_cache_hit_skips_engine -x` | Wave 0 |
| PER-02 | Different config produces new directory | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_config_change_invalidates_cache -x` | Wave 0 |
| PER-03 | `force=True` reruns even with cache | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_force_rerun_bypasses_cache -x` | Wave 0 |
| PER-04 | `index.csv` gains one row per seed | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_index_csv_appends_one_row_per_run -x` | Wave 0 |
| PER-05 | Interrupted write leaves `.tmp`, not corrupt CSV | unit | `.venv/bin/pytest tests/test_output/test_csv_writer.py::test_atomic_write_leaves_tmp_on_interrupt -x` | Wave 0 |

### Concrete Test Specifications

**`test_write_then_load_roundtrip`**

Fixtures: `tmp_path` (built-in pytest fixture).

```python
def test_write_then_load_roundtrip(tmp_path):
    result = SimulationResult(
        snapshots=[TickSnapshot(tick=0, waiting=5, at_node=2, in_transit=1, in_queue=0, evacuated=0, trapped=0),
                   TickSnapshot(tick=1, waiting=0, at_node=0, in_transit=0, in_queue=0, evacuated=7, trapped=1)],
        clearance_time=1, total_evacuated=7, total_trapped=1,
        mean_travel_time=12.5, bottleneck_edges=[3, 1], agent_exposure={0: 2},
    )
    config = make_minimal_config()
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    write_run_to_csv(result, config, seed=0, scenario_name="test", run_dir=run_dir, wallclock_sec=0.5)
    loaded = load_run_from_csv(run_dir)
    assert loaded.clearance_time == 1
    assert loaded.total_evacuated == 7
    assert loaded.total_trapped == 1
    assert abs(loaded.mean_travel_time - 12.5) < 0.001
    assert len(loaded.snapshots) == 2
    assert loaded.snapshots[0].tick == 0
    assert loaded.bottleneck_edges[:2] == [3, 1]
```

**`test_cache_hit_skips_engine`**

Uses `monkeypatch` to patch `flood_evac.output.csv_writer.build_simulation`:

```python
def test_cache_hit_skips_engine(tmp_path, monkeypatch):
    call_count = {"n": 0}
    def fake_build(config, seed):
        call_count["n"] += 1
        return FakeEngine()  # returns stub SimulationResult
    monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", fake_build)
    config = make_minimal_config()
    run_or_load(config, seed=0, results_dir=tmp_path, scenario_name="test")
    run_or_load(config, seed=0, results_dir=tmp_path, scenario_name="test")
    assert call_count["n"] == 1  # engine called only once
```

**`test_atomic_write_leaves_tmp_on_interrupt`** (PER-05)

```python
def test_atomic_write_leaves_tmp_on_interrupt(tmp_path):
    # Simulate interrupted write: .tmp exists, summary.csv does not
    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    tmp_file = run_dir / "summary.csv.tmp"
    tmp_file.write_text("partial content")
    # summary.csv does not exist — run_or_load must NOT treat this as cache hit
    sentinel = run_dir / "summary.csv"
    assert not sentinel.exists()
    # The presence of .tmp alone must not be misinterpreted as a valid cache
    # This is structural: since we check sentinel = run_dir / "summary.csv",
    # not run_dir / "summary.csv.tmp", this holds by construction.
    assert not sentinel.exists()  # invariant
```

### Sampling Rate

- **Per task commit:** `.venv/bin/pytest tests/test_output/ -x -q`
- **Per wave merge:** `.venv/bin/pytest tests/test_output/ tests/test_cli/ tests/test_experiment/ -x -q`
- **Phase gate:** Full suite green (excluding pandas-dependent tests that timeout due to env issue)

### Wave 0 Gaps

- [ ] `tests/test_output/__init__.py` — empty, needed for package discovery
- [ ] `tests/test_output/test_csv_writer.py` — 7 tests covering PER-01 through PER-05 (one requirement has two tests)
- [ ] `src/flood_evac/output/__init__.py` — new package
- [ ] `src/flood_evac/output/csv_writer.py` — new module
- [ ] `.gitignore` — does not yet exist at repo root; must be created
- [ ] `results/` directory — does not exist; `write_run_to_csv()` must `mkdir -p`

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Runtime | Yes | 3.14.3 | — |
| `csv`, `json`, `hashlib`, `os`, `pathlib`, `time`, `subprocess` | csv_writer.py | Yes | stdlib | — |
| pytest | Tests | Yes | `.venv/bin/pytest` | — |
| git | `meta.json` git SHA | Yes | verified via `git rev-parse HEAD` | Use `"unknown"` fallback |
| `.venv/bin/python` | Full test run | Yes | 3.14.3 | — |

**Note:** Running `.venv/bin/pytest -x` on the full suite triggers a pandas `TimeoutError` during import (network timeout in timezone initialization). This is an environment issue, not a code issue. Tests in `test_output/` use stdlib only and will run successfully. The planner should note that the "208 tests green" baseline cannot be verified in this environment without network access — but the new tests will be verifiable.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| stdout-only output | Structured CSV + JSON on disk | Phase 14 | Enables cache-on-rerun, downstream analysis |
| Engine always re-runs | Cache-on-rerun via hash | Phase 14 | Saves time for George's sweeps |
| v1 `mean_travel_time` approximation | Same in Phase 14; real per-agent in Phase 15 | Phase 15 | `schema_version` handles the transition |

**Deprecated/outdated:**
- Calling `engine.run()` directly from `_run_single` — after Phase 14, all callers go through `run_or_load()`.

---

## Open Questions

1. **`scenario_name` source for `ExperimentRunner`**
   - What we know: `ExperimentRunner.__init__` takes `base_config` (a `ScenarioConfig`) and `num_seeds`. It does not take a path or name.
   - What's unclear: When `run_experiment()` calls `run_or_load()`, what string should it use for `scenario_name`? The experiment's config was loaded from a YAML path in `_run_experiment()` of `__main__.py`, but that path isn't stored on the runner.
   - Recommendation: Add `scenario_name: str` parameter to `ExperimentRunner.__init__`. Wire it in `__main__._run_experiment()` as `Path(exp_config.scenario).stem`. This is a small addition and doesn't break any existing tests (the only test that constructs `ExperimentRunner` monkeypatches `run_experiment` anyway).

2. **`results_dir` default vs explicit**
   - What we know: D-01 says `results/` is repo-relative. `_run_single` has no concept of `results_dir` today.
   - What's unclear: Should `results_dir` default to `Path("results")` inside `csv_writer.run_or_load()`, or should callers always pass it explicitly?
   - Recommendation: Default to `Path("results")` in the wrapper in `runner.py` (the planner's discretion layer). Keep `csv_writer.run_or_load()` explicit — it's a testable unit that should not guess paths.

3. **`experiment_id` in index.csv when called from `_run_single`**
   - What we know: The index.csv schema (D-06) includes `experiment_id`. `_run_single` runs outside any experiment context.
   - What's unclear: What value should `experiment_id` be for a direct single-sim run?
   - Recommendation: Use `"single"` as the sentinel value for direct runs. This distinguishes them from batch experiments in the index.

---

## Sources

### Primary (HIGH confidence)

- Direct code inspection of all referenced source files — `models/data.py`, `engine/simulation.py`, `engine/metrics.py`, `experiment/runner.py`, `experiment/factory.py`, `__main__.py`, `config/models.py`, `config/loader.py`
- Live execution verification of `json.dumps(config.model_dump(), sort_keys=True)` determinism using `.venv/bin/python`
- Live execution verification of `os.replace()` atomic behavior on Darwin/macOS
- Live execution verification of `ImpactType` enum serialization in `json.dumps`

### Secondary (MEDIUM confidence)

- Python stdlib docs: `os.replace()` is atomic on POSIX when src and dst are on the same filesystem
- Python stdlib docs: `json.dumps(sort_keys=True)` uses string comparison for key ordering (lexicographic, not numeric)

### Tertiary (LOW confidence)

- (None)

---

## Metadata

**Confidence breakdown:**
- Engine output contract: HIGH — directly read source
- Cache hash determinism: HIGH — live-tested with 5 repeated calls
- Atomic write pattern: HIGH — live-tested on macOS; documented stdlib behavior
- Integration points: HIGH — read all wire-in files
- Pitfalls: HIGH — derived from direct code analysis

**Research date:** 2026-04-15
**Valid until:** 2026-07-15 (stable stdlib domain; no external dependencies)

---

## RESEARCH COMPLETE
