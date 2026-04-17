"""Per-run CSV + meta.json persistence with cache-on-rerun.

Phase 14 implementation: see .planning/phases/14-result-persistence/14-CONTEXT.md for
locked decisions D-01..D-10. Stdlib only — no pandas, no new deps (D-09).

Phase 15: agents.csv added (TRK-03). SCHEMA_VERSION bumped to 2.
Per-agent tracking columns: agent_id, origin_node, departure_tick,
arrival_tick, status, route_length_m, travel_time_sec, exposure_ticks.

Caveat (RESEARCH.md Pitfall 4): absolute paths from ScenarioLoader land in the
config dump and therefore in the cache hash. This is deterministic on a single
machine but not cross-machine portable. Acceptable for single-machine academic use.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.models.data import SimulationResult

# Module-level import so monkeypatching works in tests:
#   monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", fake_fn)
# Using lazy-style module-level import avoids circular import issues since
# csv_writer is never imported by the experiment package itself.
from flood_evac.experiment.factory import build_simulation  # noqa: E402

SCHEMA_VERSION: int = 2

_SUMMARY_COLS = [
    "scenario", "seed", "config_hash", "schema_version",
    "clearance_time", "total_evacuated", "total_trapped",
    "mean_travel_time", "top_bottleneck_edges",
    "num_ticks", "wallclock_sec",
]
_SNAPSHOT_COLS = [
    "tick", "waiting", "at_node", "in_transit",
    "in_queue", "evacuated", "trapped",
]
_INDEX_COLS = [
    "scenario", "experiment_id", "seed", "config_hash",
    "clearance_time", "total_evacuated", "total_trapped",
]
_AGENT_COLS = [
    "agent_id", "origin_node", "departure_tick", "arrival_tick",
    "status", "route_length_m", "travel_time_sec", "exposure_ticks",
]


# ---------- cache key (D-03) ----------
def compute_cache_key(config: "ScenarioConfig", seed: int) -> str:
    """sha256 of canonical config dump + seed, truncated to 8 chars.

    Canonical = json.dumps(config.model_dump(), sort_keys=True). Whitespace
    and key-order changes in the source YAML do not invalidate the cache.
    """
    canonical = json.dumps(config.model_dump(), sort_keys=True, default=str)
    payload = canonical + str(seed)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


# ---------- atomic write helper (D-07) ----------
def _write_atomic(path: Path, content: str) -> None:
    """Write content to path atomically via .tmp + os.replace()."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(str(tmp), str(path))


def _git_sha() -> str:
    """Return short git SHA of the current HEAD, or 'unknown' if not a git repo."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True, timeout=2,
        )
        return out.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired):
        return "unknown"


def _serialize_bottlenecks(edges: list[int]) -> str:
    """Serialize top 5 bottleneck edges as semicolon-separated string (Pitfall 7)."""
    return ";".join(str(e) for e in edges[:5])


def _parse_bottlenecks(s: str) -> list[int]:
    """Inverse of _serialize_bottlenecks."""
    if not s:
        return []
    return [int(x) for x in s.split(";") if x]


# ---------- write_run_to_csv (D-04, PER-01) ----------
def write_run_to_csv(
    result: "SimulationResult",
    config: "ScenarioConfig",
    seed: int,
    scenario_name: str,
    run_dir: Path,
    wallclock_sec: float,
) -> Path:
    """Write summary.csv, snapshots.csv, meta.json to run_dir. Returns run_dir.

    All writes are atomic (.tmp + os.replace per D-07 / PER-05). Creates run_dir
    if it does not exist (Pitfall 6).
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    config_hash = compute_cache_key(config, seed)

    # summary.csv — 1 data row
    summary_buf = io.StringIO()
    w = csv.DictWriter(summary_buf, fieldnames=_SUMMARY_COLS)
    w.writeheader()
    w.writerow({
        "scenario": scenario_name,
        "seed": seed,
        "config_hash": config_hash,
        "schema_version": SCHEMA_VERSION,
        "clearance_time": "" if result.clearance_time is None else result.clearance_time,
        "total_evacuated": result.total_evacuated,
        "total_trapped": result.total_trapped,
        "mean_travel_time": "" if result.mean_travel_time is None else result.mean_travel_time,
        "top_bottleneck_edges": _serialize_bottlenecks(result.bottleneck_edges),
        "num_ticks": len(result.snapshots),
        "wallclock_sec": wallclock_sec,
    })
    _write_atomic(run_dir / "summary.csv", summary_buf.getvalue())

    # snapshots.csv — 1 row per tick
    snap_buf = io.StringIO()
    w = csv.DictWriter(snap_buf, fieldnames=_SNAPSHOT_COLS)
    w.writeheader()
    for s in result.snapshots:
        w.writerow({
            "tick": s.tick, "waiting": s.waiting, "at_node": s.at_node,
            "in_transit": s.in_transit, "in_queue": s.in_queue,
            "evacuated": s.evacuated, "trapped": s.trapped,
        })
    _write_atomic(run_dir / "snapshots.csv", snap_buf.getvalue())

    # meta.json — full ScenarioConfig dump + git SHA + timestamp
    meta = {
        "config": config.model_dump(),
        "git_sha": _git_sha(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
        "scenario_name": scenario_name,
        "config_hash": config_hash,
        "agent_exposure": {str(k): v for k, v in result.agent_exposure.items()},
    }
    _write_atomic(run_dir / "meta.json", json.dumps(meta, indent=2, default=str))

    # agents.csv — 1 row per agent (Phase 15 TRK-03)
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

    return run_dir


# ---------- load_run_from_csv (PER-02 cache hit) ----------
def load_run_from_csv(run_dir: Path) -> "SimulationResult":
    """Reconstruct SimulationResult from summary.csv + snapshots.csv.

    Emits a UserWarning if the cached schema_version differs from SCHEMA_VERSION (D-05).
    """
    from flood_evac.models.data import AgentResult, PacketStatus, SimulationResult, TickSnapshot
    run_dir = Path(run_dir)

    with open(run_dir / "summary.csv", newline="") as f:
        summary_row = next(csv.DictReader(f))

    v = int(summary_row.get("schema_version", SCHEMA_VERSION))
    if v != SCHEMA_VERSION:
        warnings.warn(
            f"Cache schema v{v} != current v{SCHEMA_VERSION}. "
            "Results may be stale — re-run with --force-rerun.",
            UserWarning, stacklevel=2,
        )

    snapshots = []
    with open(run_dir / "snapshots.csv", newline="") as f:
        for row in csv.DictReader(f):
            snapshots.append(TickSnapshot(
                tick=int(row["tick"]),
                waiting=int(row["waiting"]),
                at_node=int(row["at_node"]),
                in_transit=int(row["in_transit"]),
                in_queue=int(row["in_queue"]),
                evacuated=int(row["evacuated"]),
                trapped=int(row["trapped"]),
            ))

    # agent_exposure lives in meta.json
    agent_exposure: dict[int, int] = {}
    meta_path = run_dir / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        agent_exposure = {int(k): int(v) for k, v in meta.get("agent_exposure", {}).items()}

    # agents.csv — Phase 15 (TRK-03). Gracefully handle v1 caches with no agents.csv.
    per_agent: list[AgentResult] = []
    agents_path = run_dir / "agents.csv"
    if agents_path.exists():
        with open(agents_path, newline="") as f:
            for row in csv.DictReader(f):
                per_agent.append(AgentResult(
                    agent_id=int(row["agent_id"]),
                    origin_node=int(row["origin_node"]),
                    departure_tick=int(row["departure_tick"]),
                    arrival_tick=int(row["arrival_tick"]) if row["arrival_tick"] != "" else None,
                    status=PacketStatus[row["status"]],
                    route_length_m=float(row["route_length_m"]),
                    travel_time_sec=float(row["travel_time_sec"]) if row["travel_time_sec"] != "" else None,
                    exposure_ticks=int(row["exposure_ticks"]),
                ))

    clearance = summary_row["clearance_time"]
    mtt = summary_row["mean_travel_time"]
    return SimulationResult(
        snapshots=snapshots,
        clearance_time=int(clearance) if clearance not in ("", None) else None,
        total_evacuated=int(summary_row["total_evacuated"]),
        total_trapped=int(summary_row["total_trapped"]),
        mean_travel_time=float(mtt) if mtt not in ("", None) else None,
        bottleneck_edges=_parse_bottlenecks(summary_row["top_bottleneck_edges"]),
        agent_exposure=agent_exposure,
        per_agent=per_agent,
    )


# ---------- run_or_load (PER-02, PER-03 force, D-08) ----------
def run_or_load(
    config: "ScenarioConfig",
    seed: int,
    results_dir: Path,
    scenario_name: str,
    force: bool = False,
) -> "SimulationResult":
    """Cache-or-execute: return cached SimulationResult if summary.csv exists,
    else run engine, persist, and return fresh result. Wallclock measured here.
    """
    results_dir = Path(results_dir)
    config_hash = compute_cache_key(config, seed)
    run_dir = results_dir / f"{scenario_name}__seed{seed}__{config_hash}"
    sentinel = run_dir / "summary.csv"

    if not force and sentinel.exists():
        return load_run_from_csv(run_dir)

    t0 = time.time()
    engine = build_simulation(config, seed)
    result = engine.run()
    wallclock = time.time() - t0

    write_run_to_csv(result, config, seed, scenario_name, run_dir, wallclock)
    return result


# ---------- index.csv helpers (PER-04, D-06) ----------
def append_index_row(results_dir: Path, row: dict) -> None:
    """Append a single row to results/index.csv. Creates file + header on first call."""
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    index_path = results_dir / "index.csv"

    # Header decision is size-based (Pitfall 2 safer pattern)
    write_header = True
    if index_path.exists() and index_path.stat().st_size > 0:
        write_header = False

    # Project row onto the fixed column set; missing keys become ""
    projected = {col: row.get(col, "") for col in _INDEX_COLS}

    with open(index_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=_INDEX_COLS)
        if write_header:
            w.writeheader()
        w.writerow(projected)


def load_index(results_dir: Path) -> list[dict]:
    """Read index.csv, deduplicating by (scenario, seed, config_hash) (D-06)."""
    results_dir = Path(results_dir)
    index_path = results_dir / "index.csv"
    if not index_path.exists():
        return []
    seen = set()
    rows: list[dict] = []
    with open(index_path, newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("scenario"), row.get("seed"), row.get("config_hash"))
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
    return rows
