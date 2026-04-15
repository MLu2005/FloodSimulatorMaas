# Phase 14: Result Persistence — Context

**Gathered:** 2026-04-15
**Status:** Ready for planning

<domain>
## Phase Boundary

Every completed simulation run writes a structured, cache-safe per-run directory to disk
containing `summary.csv`, `snapshots.csv`, and `meta.json`. A `run_or_load()` API returns
cached results on repeat runs without re-invoking the engine. Batch experiment runs append
one row per seed to a shared `results/index.csv`.

Requirements in scope: PER-01, PER-02, PER-03, PER-04, PER-05

Phase 15 (Per-Agent Tracking) is explicitly OUT OF SCOPE here — `agents.csv` is reserved
but not written. Do not implement AgentResult or per-agent rows in this phase.

</domain>

<decisions>
## Implementation Decisions

### Output Directory Layout
- **D-01:** `results/` is repo-relative and gitignored by default. A `results/checked_in/`
  subfolder is intentionally NOT gitignored — team members copy specific baseline runs there
  to commit them (e.g. the report baseline). The `.gitignore` entry must be:
  ```
  results/
  !results/checked_in/
  !results/checked_in/**
  ```

### Module Architecture / API Shape
- **D-02:** Two-layer architecture:
  - `flood_evac.output.csv_writer` — owns all file I/O, hash computation, atomic writes,
    and the core `run_or_load(config, seed, results_dir, force=False) -> SimulationResult`
    implementation. This is the testable unit.
  - `flood_evac.experiment.runner` — exposes a thin `run_or_load()` wrapper that calls
    into `csv_writer`. `__main__._run_single` and George's sweep harness (Phase 18) both
    call the runner-level wrapper, not `csv_writer` directly.
  - New module path: `src/flood_evac/output/csv_writer.py` (new `output/` package)

### Cache Key
- **D-03 (from existing plan):** Cache key = `sha256(canonical_pydantic_config_dump + str(seed))[:8]`
  where `canonical_pydantic_config_dump` = `json.dumps(config.model_dump(), sort_keys=True)`.
  YAML whitespace and key-order changes do NOT invalidate the cache.
  Directory name: `results/<scenario_name>__seed<N>__<hash8>/`

### Output File Shapes
- **D-04 (from existing plan):**
  - `summary.csv` — 1 row: `scenario, seed, config_hash, schema_version, clearance_time,
    total_evacuated, total_trapped, mean_travel_time, top_bottleneck_edges, num_ticks, wallclock_sec`
  - `snapshots.csv` — 1 row per tick: `tick, waiting, at_node, in_transit, in_queue, evacuated, trapped`
  - `meta.json` — full `ScenarioConfig` dump + git SHA + timestamp

### Schema Versioning
- **D-05:** `summary.csv` includes a `schema_version` column with value `1` for Phase 14.
  When Phase 15 lands and changes `mean_travel_time` semantics (from approximation to real
  per-agent mean), schema bumps to `2`. The loader must warn (not crash) when it encounters
  a v1 cache after a v2 upgrade. A clear `SCHEMA_VERSION = 1` constant in `csv_writer.py`.

### `index.csv` Collision Policy
- **D-06:** `results/index.csv` is **append-always** — every `run_or_load()` call appends
  a row unconditionally (even on cache hits, to make re-runs visible in the index).
  A `load_index(results_dir) -> list[dict]` helper deduplicates by
  `(scenario, seed, config_hash)` on read — callers always get clean data.
  Columns: `scenario, experiment_id, seed, config_hash, clearance_time, total_evacuated,
  total_trapped` (per PER-04).

### Atomic Writes
- **D-07 (from existing plan):** All file writes use `.tmp` → `rename()` pattern (PER-05).
  Write to `summary.csv.tmp`, then `os.replace()` to `summary.csv`. Interrupted writes
  leave a `.tmp` file, not a partial `summary.csv` that future runs would trust.

### Force Rerun
- **D-08 (from existing plan):** `force=False` kwarg on `run_or_load()` and a
  `--force-rerun` CLI flag in `__main__`. When force=True, skip cache check and re-run
  engine even if `summary.csv` exists.

### Dependencies
- **D-09 (from existing plan):** Stdlib only — `csv`, `json`, `hashlib`, `os`, `pathlib`.
  No pandas, no new dependencies. Matches the "stdlib-only models" convention in
  `models/data.py`.

### Forward Hook for Phase 15
- **D-10:** Reserve `agents.csv` filename in the run directory now. Do NOT write it.
  Add a comment in `write_run_to_csv()` noting planned columns:
  `agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m,
  travel_time_sec, exposure_ticks`. This prevents a directory-layout migration in Phase 15.

### Agent Discretion
- Exact Python idiom for the `run_or_load()` wrapper in `runner.py` (one-liner delegate is fine)
- Whether `output/` package gets an `__init__.py` that re-exports `run_or_load` at the
  package level
- Internal helper naming within `csv_writer.py`

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Engine Output Surface
- `src/flood_evac/models/data.py` — `SimulationResult`, `TickSnapshot` dataclasses (what gets serialized)
- `src/flood_evac/experiment/runner.py` — `ExperimentRunner.run_experiment()` (wire-in point for index.csv)
- `src/flood_evac/experiment/factory.py` — `build_simulation(config, seed)` (called inside run_or_load)
- `src/flood_evac/__main__.py` — `_run_single` and `_run_experiment` (CLI wire-in points)

### Configuration
- `src/flood_evac/config/models.py` — `ScenarioConfig` with `model_dump()` for cache key
- `scenarios/maastricht_baseline.yaml` — reference scenario for smoke tests

### Requirements
- `.planning/REQUIREMENTS.md` §Result Persistence — PER-01 through PER-05 (exact acceptance criteria)

### Pre-existing Design Document
- `.planning/omar-csv-export-plan.md` — Omar's detailed pre-planning doc. Sections 3–10
  are directly implementable. Decisions above supersede Section 9 open questions.

### Tests
- `tests/` — existing 208-test suite must stay green
- Target: add `tests/test_output/test_csv_writer.py` with 6 tests (per plan Section 7)

</canonical_refs>

<deferred>
## Deferred Ideas

- `--seeds 0,1,2,...` flag for selective force-rerun of a sweep subset (George's use case —
  noted for Phase 18 planning)
- `results/checked_in/` auto-copy tooling (nice-to-have, not needed for Phase 14)
- Schema migration utility to upgrade v1 caches to v2 (Phase 15 concern)

</deferred>
