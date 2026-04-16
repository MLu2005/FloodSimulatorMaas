# Phase 15: Per-Agent Tracking - Research

**Researched:** 2026-04-16
**Domain:** Python dataclass extension, simulation engine hook points, CSV persistence
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| TRK-01 | `Agent` records `arrival_tick` when it transitions to `EVACUATED`; engine retains original `departure_tick` (post-delay) so per-agent travel time is computable | `Agent` dataclass in `models/data.py` has no `arrival_tick` field; `departure_tick` + `departure_delay` both exist; two EVACUATED transition sites found in `MovementEngine._process_queues()` |
| TRK-02 | `SimulationResult` exposes `per_agent: list[AgentResult]` with all 8 fields | `SimulationResult` dataclass in `models/data.py` has no `per_agent` field; `AgentResult` dataclass does not yet exist; both need to be added |
| TRK-03 | Per-run CSV directory adds `agents.csv` (one row per agent) populated from `per_agent` | `write_run_to_csv()` in `csv_writer.py` has reserved comment `# NOTE (D-10): agents.csv reserved for Phase 15` at line 163; the placeholder is in place |
| TRK-04 | `MetricsCollector.build_result()` recomputes `mean_travel_time` from real per-agent arrival data instead of v1 approximation | v1 approximation code is lines 126–133 of `metrics.py`; replacement is straightforward once `arrival_tick` is recorded |
</phase_requirements>

---

## Summary

Phase 15 is entirely within this codebase — no new external dependencies, no new packages. The four requirements decompose into four precise changes spread across five files.

**TRK-01** requires two additions to the `Agent` dataclass: an `arrival_tick: int | None = None` field. The engine already calls `agent.status = PacketStatus.EVACUATED` in two places inside `MovementEngine._process_queues()` (lines 153 and 155). Both sites must also set `agent.arrival_tick = current_tick`. The simulation `current_tick` is not directly accessible from `MovementEngine`; it must be passed in (either injected into the engine at construction, or threaded through `step()` as a parameter).

**TRK-02** requires a new `AgentResult` dataclass and a `per_agent: list[AgentResult]` field on `SimulationResult`. `AgentResult` holds the 8 scalar fields defined in D-10: `agent_id, origin_node, departure_tick, arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks`. `MetricsCollector.build_result()` constructs this list from `demand_layer.all_agents` + the `_agent_exposure` dict it already tracks.

**TRK-03** is a single new write block in `write_run_to_csv()` following the existing atomic-write pattern. The column schema is already documented in the Phase 14 reserved comment. `load_run_from_csv()` must also load `agents.csv` to reconstruct `per_agent` on cache-hit paths. The `SCHEMA_VERSION` must be bumped from 1 to 2 (D-05 in Phase 14 CONTEXT.md locked this commitment).

**TRK-04** replaces approximately 7 lines in `MetricsCollector.build_result()`. The new formula: filter agents where `arrival_tick is not None` and `status == EVACUATED`; for each, `travel_sec = (arrival_tick - (departure_tick + departure_delay)) * tick_duration_sec`; take the mean. If zero evacuated agents, result is `None`.

The existing test suite (208 tests) must remain green throughout. The Phase 14 smoke test `test_cli_smoke_end_to_end` explicitly asserts `agents.csv` does NOT exist after Phase 14 — after Phase 15, this assertion is inverted and the test must be updated.

**Primary recommendation:** Implement in three waves — (1) extend `Agent` + `AgentResult` + `SimulationResult` dataclasses, (2) hook `arrival_tick` recording in `MovementEngine` and rebuild `per_agent` in `MetricsCollector`, (3) write `agents.csv` in `csv_writer.py` with schema version bump.

---

## Standard Stack

### Core (all stdlib — no new dependencies)

| Module | Version | Purpose | Why Standard |
|--------|---------|---------|--------------|
| `csv` | stdlib | Write/read `agents.csv` | Consistent with Phase 14 pattern (D-09 locked: stdlib only) |
| `dataclasses` | stdlib | `AgentResult` dataclass | Consistent with `Agent`, `SimulationResult`, `TickSnapshot` |
| `enum` | stdlib | `AgentResult.status` field type | `PacketStatus` enum already used throughout |

**Installation:** None required. All modules already in use.

---

## Architecture Patterns

### Recommended New/Modified Files

```
src/flood_evac/
├── models/
│   └── data.py          # ADD: AgentResult dataclass, arrival_tick to Agent,
│                        #       per_agent field to SimulationResult
├── engine/
│   ├── movement.py      # MODIFY: record arrival_tick at both EVACUATED sites
│   └── metrics.py       # MODIFY: build per_agent list, recompute mean_travel_time
└── output/
    └── csv_writer.py    # MODIFY: write + load agents.csv; bump SCHEMA_VERSION to 2

tests/
├── test_models/         # ADD: test_agent_result.py — AgentResult dataclass tests
├── test_engine/
│   ├── test_movement.py # ADD: test arrival_tick recorded on EVACUATED
│   └── test_metrics.py  # ADD: test per_agent list built; test TRK-04 mean_travel_time
└── test_output/
    └── test_csv_writer.py  # ADD/MODIFY: agents.csv write/load; schema v2 test
```

### Pattern 1: AgentResult Dataclass

**What:** A pure dataclass holding the 8 per-agent result fields.
**When to use:** Constructed by `MetricsCollector.build_result()` after the run.

```python
# Source: models/data.py — follow existing Agent/TickSnapshot/SimulationResult pattern
@dataclass
class AgentResult:
    agent_id: int
    origin_node: int
    departure_tick: int
    arrival_tick: int | None
    status: PacketStatus
    route_length_m: float
    travel_time_sec: float | None
    exposure_ticks: int
```

The `status` field holds the terminal `PacketStatus` (EVACUATED or TRAPPED). `arrival_tick` is `None` for TRAPPED agents. `travel_time_sec` is `None` for TRAPPED agents. `route_length_m` is derived from the agent's final `route` list and the `length_m` edge attribute.

### Pattern 2: arrival_tick Recording in MovementEngine

**What:** Set `agent.arrival_tick = current_tick` at the two EVACUATED transition points.
**When to use:** Both call sites in `_process_queues()` where `agent.status = PacketStatus.EVACUATED` is set.

The problem: `MovementEngine` does not know the current tick. The `SimulationEngine.step()` calls `self.movement_engine.step()` at Phase 7 (line 131 of `simulation.py`) without passing the tick.

**Simplest fix:** Add `tick: int` parameter to `MovementEngine.step()`. The simulation engine already holds `self.current_tick` at that point. Call becomes `self.movement_engine.step(self.current_tick)`.

```python
# Source: engine/movement.py
def step(self, tick: int) -> None:
    self._advance_transit(tick)   # or pass tick only to _process_queues
    self._process_queues(tick)
    self._sync_network_state()

def _process_queues(self, tick: int) -> None:
    # ...existing logic...
    # At both EVACUATED transition points:
    agent.status = PacketStatus.EVACUATED
    agent.arrival_tick = tick   # TRK-01
```

**Alternative (no signature change):** Store tick as instance variable `self._current_tick` set in `step()` before calling `_process_queues()`. Slightly less clean but avoids threading tick through all internal methods.

**Recommendation:** Pass `tick` to `step()` for explicitness. Update the one call site in `SimulationEngine.step()`. Update mock calls in `test_simulation.py` (the existing `test_step_calls_phases_in_order` mocks `movement_engine.step` with `MagicMock()` — no change needed since MagicMock accepts any args).

### Pattern 3: route_length_m Computation

**What:** Sum of `length_m` for each edge in the agent's final `route`.
**When to use:** Computed in `MetricsCollector.build_result()` using the network graph.

```python
# Source: engine/metrics.py — build_result() already has access to network_state
def _compute_route_length(agent, network_state) -> float:
    total = 0.0
    route = agent.route
    graph = network_state._canonical.graph
    for i in range(len(route) - 1):
        u, v = route[i], route[i + 1]
        data = graph.get_edge_data(u, v, 0)
        if data:
            total += data.get("length_m", 0.0)
    return total
```

For TRAPPED agents whose route may be partial or empty: return `0.0` or the partial length — either is acceptable. Use `0.0` for simplicity and document.

### Pattern 4: agents.csv Write/Load

**What:** New file written atomically in `write_run_to_csv()`; loaded in `load_run_from_csv()`.
**When to use:** Immediately after `snapshots.csv` write in `write_run_to_csv()`.

```python
# Source: csv_writer.py — follow existing atomic-write pattern
_AGENT_COLS = [
    "agent_id", "origin_node", "departure_tick", "arrival_tick",
    "status", "route_length_m", "travel_time_sec", "exposure_ticks",
]

# In write_run_to_csv():
agent_buf = io.StringIO()
w = csv.DictWriter(agent_buf, fieldnames=_AGENT_COLS)
w.writeheader()
for ar in result.per_agent:
    w.writerow({
        "agent_id": ar.agent_id,
        "origin_node": ar.origin_node,
        "departure_tick": ar.departure_tick,
        "arrival_tick": "" if ar.arrival_tick is None else ar.arrival_tick,
        "status": ar.status.name,
        "route_length_m": ar.route_length_m,
        "travel_time_sec": "" if ar.travel_time_sec is None else ar.travel_time_sec,
        "exposure_ticks": ar.exposure_ticks,
    })
_write_atomic(run_dir / "agents.csv", agent_buf.getvalue())
```

For loading: `arrival_tick = int(row["arrival_tick"]) if row["arrival_tick"] != "" else None`. Status: `PacketStatus[row["status"]]` (enum by name lookup).

### Pattern 5: mean_travel_time Recomputation (TRK-04)

**What:** Replace v1 approximation with mean of actual per-agent travel times.

```python
# Source: engine/metrics.py — replaces lines 126-133 (the approximation block)
evacuated_times = [
    ar.travel_time_sec
    for ar in per_agent_list
    if ar.travel_time_sec is not None
]
mean_travel_time = sum(evacuated_times) / len(evacuated_times) if evacuated_times else None
```

`travel_time_sec` for each evacuated agent = `(arrival_tick - effective_departure) * tick_duration_sec` where `effective_departure = departure_tick + departure_delay`.

### Anti-Patterns to Avoid

- **Do not compute `route_length_m` from `agent.route` post-run without the graph.** `route` is a list of node IDs; edge lengths live in the graph. `MetricsCollector.build_result()` already receives `network_state` — this is the correct computation site.
- **Do not store `arrival_tick` on `PacketStatus.TRAPPED` agents as 0.** Use `None`. 0 is a valid tick value and would corrupt travel-time calculations.
- **Do not bump `SCHEMA_VERSION` without updating `load_run_from_csv()`.** The loader must handle v1 caches (no `agents.csv` present) gracefully — if `agents.csv` does not exist in a cached run dir, return an empty `per_agent=[]` list rather than crashing.
- **Do not change the signature of `MovementEngine.step()` without updating all call sites and test mocks.** There is one call site: `SimulationEngine.step()` line 131. Tests that mock `movement_engine.step` with `MagicMock()` are unaffected.
- **Do not forget `_advance_transit()`.** Agents transition from IN_TRANSIT to IN_QUEUE in `_advance_transit()`, not to EVACUATED. All EVACUATED transitions happen in `_process_queues()`. Only `_process_queues()` needs the tick.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| CSV serialization of `agents.csv` | Custom write logic | `csv.DictWriter` with `_write_atomic` | Identical pattern to `summary.csv` and `snapshots.csv` in Phase 14 |
| Enum round-trip in CSV | Custom serialization | `PacketStatus[row["status"]]` for read; `ar.status.name` for write | Python enum `.name` attribute is stable |
| Route length calculation | Custom graph traversal | `graph.get_edge_data(u, v, 0).get("length_m", 0.0)` in a loop | NetworkX's `get_edge_data` is the correct accessor; edges already have `length_m` attribute |
| Atomic write for agents.csv | New temp-file logic | Reuse existing `_write_atomic()` helper | Already defined and tested in `csv_writer.py` |

---

## Common Pitfalls

### Pitfall 1: Two EVACUATED Transition Sites in MovementEngine

**What goes wrong:** `arrival_tick` is set in only one of the two EVACUATED transition sites, so some evacuated agents have `arrival_tick = None`.

**Why it happens:** `_process_queues()` has two branches that set `agent.status = PacketStatus.EVACUATED`: line 153 (`target_key not in self.transit_list`) and line 155 (`next_node is None`). Both must record `arrival_tick`.

**How to avoid:** Grep for `PacketStatus.EVACUATED` in `movement.py` — there are exactly two assignments. Both must also set `agent.arrival_tick = tick`.

**Warning signs:** `test_agents_csv_evacuated_has_arrival_tick` fails intermittently depending on agent route length.

### Pitfall 2: Schema Version 1 Cache Files After Phase 15 Upgrade

**What goes wrong:** `load_run_from_csv()` is called on a Phase 14 run directory (no `agents.csv`). If the loader unconditionally opens `agents.csv`, it crashes with `FileNotFoundError`.

**Why it happens:** Phase 14 deliberately did not write `agents.csv` (D-10). Old run directories will not have it.

**How to avoid:** In `load_run_from_csv()`, check `(run_dir / "agents.csv").exists()` before reading. If absent, return `per_agent=[]`. This is also the correct v1 → v2 migration: old caches remain loadable, just with an empty `per_agent`. The existing `schema_version` warning covers the semantic change in `mean_travel_time`.

**Warning signs:** `FileNotFoundError: agents.csv` when running with `--force-rerun=False` on an existing results directory.

### Pitfall 3: departure_tick vs effective departure in travel_time_sec

**What goes wrong:** `travel_time_sec` is computed as `(arrival_tick - departure_tick) * tick_duration_sec`, ignoring `departure_delay`, so agents with a delay show inflated travel times.

**Why it happens:** The v1 approximation uses `departure_tick + departure_delay` (see `metrics.py` lines 128–129). The v2 formula must do the same.

**How to avoid:** Use `effective_departure = agent.departure_tick + agent.departure_delay` for the per-agent travel time. This is consistent with how the v1 approximation already computed `avg_departure`.

**Warning signs:** `mean_travel_time` in `summary.csv` v2 is systematically higher than expected for heterogeneous scenarios.

### Pitfall 4: Existing test asserts agents.csv does NOT exist

**What goes wrong:** `tests/test_output/test_csv_writer.py::test_cli_smoke_end_to_end` at line 194 explicitly asserts `assert not (run_dir / "agents.csv").exists()`. After Phase 15 starts writing `agents.csv`, this assertion becomes the opposite.

**How to avoid:** Update that assertion to `assert (run_dir / "agents.csv").exists()` in the same plan wave that adds the `agents.csv` write to `write_run_to_csv()`.

**Warning signs:** `AssertionError` in `test_cli_smoke_end_to_end` after implementing TRK-03.

### Pitfall 5: `fake_result` fixture has no `per_agent` field

**What goes wrong:** Phase 14's `conftest.py` `fake_result` fixture constructs `SimulationResult(...)` without `per_agent`. After adding `per_agent` as a field to `SimulationResult`, this fixture will either fail (if the field has no default) or silently use an empty list.

**How to avoid:** Give `per_agent` a `field(default_factory=list)` default in `SimulationResult`. Update `fake_result` in `conftest.py` to include sample `AgentResult` objects for tests that need them.

### Pitfall 6: route may be empty for some agents

**What goes wrong:** An agent that was TRAPPED immediately (routed to TRAPPED in `_route_activated_agents` because no path exists) may have an empty `route` list. `_compute_route_length` would return `0.0`, which is correct, but code must not crash on an empty list.

**How to avoid:** Loop `for i in range(len(route) - 1)` handles empty and single-node routes without crashing (range produces an empty iterator).

---

## Code Examples

Verified from direct source inspection:

### Existing EVACUATED transition sites in movement.py (lines 147-155)

```python
# Source: src/flood_evac/engine/movement.py — _process_queues()
# Site 1: next_node found but target edge not in transit_list
if target_key in self.transit_list:
    self.add_agent_to_edge(agent, target_key)
else:
    agent.status = PacketStatus.EVACUATED   # <-- TRK-01: also set arrival_tick here

# Site 2: next_node is None (route exhausted)
if next_node is not None:
    # ...above block...
else:
    agent.status = PacketStatus.EVACUATED   # <-- TRK-01: also set arrival_tick here
```

### v1 mean_travel_time approximation (lines 126-133 of metrics.py)

```python
# Source: src/flood_evac/engine/metrics.py — to be REPLACED by TRK-04
mean_travel_time: float | None = None
if total_evacuated > 0 and clearance_tick is not None:
    avg_departure = sum(
        a.departure_tick + a.departure_delay for a in agents
    ) / total
    travel_ticks = clearance_tick - avg_departure
    mean_travel_time = max(0.0, travel_ticks * self._config.tick_duration_sec)
```

### agents.csv column schema (from D-10 comment in csv_writer.py line 165)

```
# Planned columns: agent_id, origin_node, departure_tick, arrival_tick,
#                  status, route_length_m, travel_time_sec, exposure_ticks.
```

This exact schema is what TRK-02/TRK-03 must implement.

---

## Integration Points (verified)

### 1. `SimulationEngine.step()` — line 131

Current call: `self.movement_engine.step()`
After TRK-01: `self.movement_engine.step(self.current_tick)`

`self.current_tick` is already incremented to the current tick value at this point (Phase 1 sets it at line 112 of `simulation.py`).

### 2. `MetricsCollector.build_result()` — lines 90-158

This method already receives `demand_layer` (access to `demand_layer.all_agents`) and `network_state` (access to `network_state._canonical.graph`). It already iterates over all agents to compute `total_evacuated`/`total_trapped`. The `per_agent` list construction is a natural extension of the existing loop.

The `_agent_exposure` dict (`agent_id -> ticks`) is already tracked and available at `self._agent_exposure` — maps directly to `AgentResult.exposure_ticks`.

### 3. `write_run_to_csv()` — lines 101-167 of csv_writer.py

The reserved comment at line 163 marks the exact insertion point for the `agents.csv` write block. The existing `_write_atomic` helper, `_SUMMARY_COLS`/`_SNAPSHOT_COLS` pattern, and `io.StringIO` buffer approach apply identically.

### 4. `load_run_from_csv()` — lines 171-220 of csv_writer.py

Must reconstruct `per_agent: list[AgentResult]` from `agents.csv`. The `SimulationResult` constructor call at lines 211-219 gains a `per_agent=per_agent` argument. `AgentResult` import added alongside `SimulationResult` import.

### 5. `test_cli_smoke_end_to_end` — line 194 of test_csv_writer.py

The assertion `assert not (run_dir / "agents.csv").exists()` must flip to a positive assertion in the same plan wave as TRK-03 implementation.

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| No per-agent records | `AgentResult` list on `SimulationResult` | Phase 15 | Enables downstream Godot visualization (VIZ-03) |
| v1 `mean_travel_time` approximation | Exact mean from real arrival ticks | Phase 15 (TRK-04) | `summary.csv` schema bumps to v2 |
| `agents.csv` reserved but unwritten | `agents.csv` written in every run | Phase 15 (TRK-03) | Cache hit path must load it |

**SCHEMA_VERSION bump:** Phase 14 CONTEXT.md D-05 explicitly committed to this: "When Phase 15 lands and changes `mean_travel_time` semantics (from approximation to real per-agent mean), schema bumps to 2." This is a locked decision from Phase 14.

---

## Validation Architecture

> `nyquist_validation: true` in `.planning/config.json`.

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (`.venv/bin/pytest`) |
| Config file | `pyproject.toml` — `pythonpath = ["src"]`, `testpaths = ["tests"]` |
| Quick run command | `.venv/bin/pytest tests/test_models/ tests/test_engine/ tests/test_output/ -x -q` |
| Full suite command | `.venv/bin/pytest -x -q` |

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| TRK-01 | `Agent` has `arrival_tick` field; it is `None` initially | unit | `pytest tests/test_models/ -x -q -k "arrival_tick"` | Wave 0 |
| TRK-01 | `arrival_tick` is set when agent transitions to EVACUATED | integration | `pytest tests/test_engine/test_movement.py -x -q -k "arrival_tick"` | Wave 0 |
| TRK-01 | TRAPPED agents have `arrival_tick = None` | unit | `pytest tests/test_engine/test_movement.py -x -q -k "trapped_no_arrival"` | Wave 0 |
| TRK-02 | `AgentResult` dataclass has all 8 fields | unit | `pytest tests/test_models/ -x -q -k "agent_result"` | Wave 0 |
| TRK-02 | `SimulationResult.per_agent` populated after `build_result()` | integration | `pytest tests/test_engine/test_metrics.py -x -q -k "per_agent"` | Wave 0 |
| TRK-02 | TRAPPED agents appear in `per_agent` with `arrival_tick=None` | integration | `pytest tests/test_engine/test_metrics.py -x -q -k "trapped_in_per_agent"` | Wave 0 |
| TRK-03 | `agents.csv` is written to run dir | integration | `pytest tests/test_output/test_csv_writer.py -x -q -k "agents_csv"` | Wave 0 |
| TRK-03 | `agents.csv` row count == len(per_agent) | unit | `pytest tests/test_output/test_csv_writer.py -x -q -k "agents_csv_row_count"` | Wave 0 |
| TRK-03 | Cache hit loads `per_agent` from `agents.csv` | integration | `pytest tests/test_output/test_csv_writer.py -x -q -k "agents_csv_load"` | Wave 0 |
| TRK-03 | v1 cached run (no `agents.csv`) loads with `per_agent=[]` | unit | `pytest tests/test_output/test_csv_writer.py -x -q -k "v1_cache_no_agents"` | Wave 0 |
| TRK-04 | `mean_travel_time` uses real per-agent data, not approximation | unit | `pytest tests/test_engine/test_metrics.py -x -q -k "mean_travel_time_real"` | Wave 0 |
| TRK-04 | `mean_travel_time = None` when no agents evacuated | unit | `pytest tests/test_engine/test_metrics.py -x -q -k "mean_travel_time_none"` | Wave 0 |

### Sampling Rate

- **Per task commit:** `.venv/bin/pytest tests/test_models/ tests/test_engine/ tests/test_output/ -x -q`
- **Per wave merge:** `.venv/bin/pytest -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

All test files need stubs before implementation begins:

- [ ] `tests/test_models/test_agent_result.py` — covers TRK-01 (`Agent.arrival_tick`), TRK-02 (`AgentResult` dataclass shape)
- [ ] Test additions in `tests/test_engine/test_metrics.py` — covers TRK-02 (`per_agent` list built), TRK-04 (`mean_travel_time` real)
- [ ] Test additions in `tests/test_engine/test_movement.py` — covers TRK-01 (arrival_tick recorded on EVACUATED)
- [ ] Test additions in `tests/test_output/test_csv_writer.py` — covers TRK-03 (agents.csv write + load + v1 compat)

Existing infrastructure (`tests/test_output/conftest.py` `fake_result` fixture, `minimal_config` fixture) can be extended in-place.

---

## Environment Availability

Step 2.6: SKIPPED — Phase 15 is purely code changes within the existing Python package. No external tools, services, databases, or CLI utilities beyond those already confirmed present in Phase 14 research are required.

---

## Open Questions

1. **Where to pass `tick` to `MovementEngine`**
   - What we know: Two options — parameter on `step(tick)` vs instance variable `self._current_tick`.
   - What's unclear: Tests mock `movement_engine.step` with `MagicMock()` in `test_simulation.py`. Adding a positional parameter to `step()` is backward-compatible with `MagicMock` (it accepts any args). Storing as instance variable avoids signature change but is less explicit.
   - Recommendation: Add `tick: int` parameter to `MovementEngine.step()`. Update the one call site in `SimulationEngine.step()`. All test mocks (`MagicMock().step(tick)`) work without change.

2. **`route_length_m` for TRAPPED agents with partial routes**
   - What we know: TRAPPED agents may have a partial route (some edges traversed before trapping), an empty route (trapped before departure), or a full route (trapped mid-transit).
   - What's unclear: Should `route_length_m` reflect the full planned route or only edges actually traversed?
   - Recommendation: Use the full `agent.route` list length (planned route) for simplicity and consistency. Both EVACUATED and TRAPPED agents use the same formula. Document this choice in code.

3. **`fake_result` fixture update scope**
   - What we know: The existing `fake_result` in `tests/test_output/conftest.py` has no `per_agent`. Adding `per_agent` with a default of `[]` to `SimulationResult` means existing tests still construct it without `per_agent`. Tests that specifically verify `agents.csv` will need a `fake_result_with_agents` variant or an updated fixture.
   - Recommendation: Add `per_agent: list[AgentResult] = field(default_factory=list)` to `SimulationResult`. Update `fake_result` in `conftest.py` to include 2 sample `AgentResult` objects (one EVACUATED, one TRAPPED) so TRK-03 tests have realistic data.

---

## Sources

### Primary (HIGH confidence)

- Direct code inspection of `src/flood_evac/models/data.py` — `Agent`, `SimulationResult`, `PacketStatus` dataclasses
- Direct code inspection of `src/flood_evac/engine/movement.py` — all EVACUATED transition sites confirmed at lines 153 and 155
- Direct code inspection of `src/flood_evac/engine/metrics.py` — v1 approximation at lines 126–133; `_agent_exposure` dict confirmed available
- Direct code inspection of `src/flood_evac/engine/simulation.py` — `step()` call to `movement_engine.step()` at line 131; `self.current_tick` available
- Direct code inspection of `src/flood_evac/output/csv_writer.py` — D-10 reserved comment at line 163; `_write_atomic` helper; `SCHEMA_VERSION = 1`
- Direct code inspection of `tests/test_output/test_csv_writer.py` — `test_cli_smoke_end_to_end` assertion at line 194 that must be inverted
- Direct code inspection of `.planning/phases/14-result-persistence/14-CONTEXT.md` — D-05 locked schema bump commitment; D-10 reserved comment decision

### Secondary (MEDIUM confidence)

- (None required — all findings are from direct source inspection with HIGH confidence)

### Tertiary (LOW confidence)

- (None)

---

## Metadata

**Confidence breakdown:**
- Dataclass extension pattern: HIGH — models/data.py directly read; follows established pattern
- EVACUATED hook sites: HIGH — movement.py directly read; exactly two sites identified
- mean_travel_time replacement: HIGH — metrics.py lines 126-133 directly read; replacement logic straightforward
- agents.csv write/load: HIGH — csv_writer.py directly read; placeholder comment confirmed; Phase 14 pattern reuses identically
- Schema version bump: HIGH — locked in Phase 14 D-05 decision

**Research date:** 2026-04-16
**Valid until:** 2026-07-16 (internal codebase domain; no external dependencies)
