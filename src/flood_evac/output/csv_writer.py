"""Per-run CSV and meta.json persistence with cache on rerun logic."""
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

from flood_evac.output.godot_json import (
    write_agent_positions_godot_json,
    write_network_godot_json,
)

if TYPE_CHECKING:
    from flood_evac.config.models import ScenarioConfig
    from flood_evac.models.data import SimulationResult

# Module-level import so monkeypatching works in tests:
#   monkeypatch.setattr("flood_evac.output.csv_writer.build_simulation", fake_fn)
# Using lazy-style module-level import avoids circular import issues since
# csv_writer is never imported by the experiment package itself.
from flood_evac.experiment.factory import build_simulation

SCHEMA_VERSION: int = 6

_SUMMARY_COLS = [
    "scenario", "seed", "config_hash", "schema_version",
    "clearance_time", "total_evacuated", "total_trapped",
    "gridlock_onset_tick", "max_queue_ratio",
    "mean_travel_time", "top_bottleneck_edges",
    "num_ticks", "wallclock_sec",
    "routing_strategy", "compliance_rate",
    "information_access", "local_knowledge_baseline",
]
_SNAPSHOT_COLS = [
    "tick", "waiting", "at_node", "in_transit",
    "in_queue", "evacuated", "trapped",
]
_INDEX_COLS = [
    "scenario", "experiment_id", "variant", "params_json", "seed", "config_hash",
    "clearance_time", "total_evacuated", "total_trapped",
    "gridlock_onset_tick", "max_queue_ratio",
    "routing_strategy", "compliance_rate",
    "information_access", "local_knowledge_baseline",
]
_AGENT_COLS = [
    "agent_id", "origin_node", "departure_tick", "arrival_tick",
    "status", "route_length_m", "travel_time_sec", "exposure_ticks",
    "num_vehicles", "departure_delay", "effective_departure_tick",
    "compliance_rate", "information_access", "rerouting_willingness",
    "vehicle_type", "risk_tolerance", "max_flood_depth_crossable",
    "evacuation_order_adherence", "local_knowledge", "known_exit_count",
    "initial_target_exit_node", "target_exit_node", "actual_exit_node",
    "reroute_count", "last_reroute_reason", "lookahead_edges",
    "route_discovery_mode", "route_discovery_delay_ticks",
    "route_search_ticks", "route_failure_count",
    "panic_level", "household_size",
]


# cache key
# writer: Omar
def compute_cache_key(config: "ScenarioConfig", seed: int) -> str:
    """
    Uses json.dumps with sort_keys=True so whitespace and key-order
    differences in the source YAML don't produce different hashes
    """
    canonical = json.dumps(config.model_dump(), sort_keys=True, default=str)
    payload = canonical + str(seed)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]


# atomic write
# writer: Omar
def _write_atomic(path: Path, content: str) -> None:
    """Write content to path atomically via a .tmp file and os.replace()."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8", newline="")
    os.replace(str(tmp), str(path))


# writer: Omar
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


# writer: Omar
def _serialize_bottlenecks(edges: list[int]) -> str:
    """Serialize top 5 bottleneck edges as a semicolon separated string"""
    return ";".join(str(e) for e in edges[:5])


# writer: Omar
def _parse_bottlenecks(s: str) -> list[int]:
    """Inverse of _serialize_bottlenecks"""
    if not s:
        return []
    return [int(x) for x in s.split(";") if x]


def _optional_int_field_from_summary(row: dict[str, str], key: str) -> int | None:
    """Parse optional integer from summary row (empty string = None)"""
    value = row.get(key, "")
    return int(value) if value != "" else None


def _float_field_from_summary(row: dict[str, str], key: str) -> float:
    """Parse float from summary row (empty string = 0.0)"""
    value = row.get(key, "")
    return float(value) if value != "" else 0.0


#  write_run_to_csv 
# writer: Omar
def write_run_to_csv(
    result: "SimulationResult",
    config: "ScenarioConfig",
    seed: int,
    scenario_name: str,
    run_dir: Path,
    wallclock_sec: float,
) -> Path:
    """Write summary.csv, snapshots.csv, agents.csv, and meta.json to run_dir. Returns run_dir.

    All writes are atomic (written to a .tmp file first, then renamed). Creates
    run_dir if it does not exist.
    """
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)

    config_hash = compute_cache_key(config, seed)

    # summary.csv, 1 data row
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
        "gridlock_onset_tick": "" if result.gridlock_onset_tick is None else result.gridlock_onset_tick,
        "max_queue_ratio": round(result.max_queue_ratio, 4),
        "mean_travel_time": "" if result.mean_travel_time is None else result.mean_travel_time,
        "top_bottleneck_edges": _serialize_bottlenecks(result.bottleneck_edges),
        "num_ticks": len(result.snapshots),
        "wallclock_sec": wallclock_sec,
        "routing_strategy": config.routing.strategy,
        "compliance_rate": config.behavior.compliance_rate,
        "information_access": config.behavior.information_access,
        "local_knowledge_baseline": config.behavior.local_knowledge_baseline,
    })
    _write_atomic(run_dir / "summary.csv", summary_buf.getvalue())

    # snapshots.csv, 1 row per tick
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

    # meta.json, full ScenarioConfig dump + git SHA + timestamp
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

    # agents.csv, 1 row per agent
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
            "num_vehicles": ar.num_vehicles,
            "departure_delay": ar.departure_delay,
            "effective_departure_tick": ar.effective_departure_tick,
            "compliance_rate": ar.compliance_rate,
            "information_access": ar.information_access,
            "rerouting_willingness": ar.rerouting_willingness,
            "vehicle_type": ar.vehicle_type,
            "risk_tolerance": ar.risk_tolerance,
            "max_flood_depth_crossable": ar.max_flood_depth_crossable,
            "evacuation_order_adherence": ar.evacuation_order_adherence,
            "local_knowledge": ar.local_knowledge,
            "known_exit_count": ar.known_exit_count,
            "initial_target_exit_node": "" if ar.initial_target_exit_node is None else ar.initial_target_exit_node,
            "target_exit_node": "" if ar.target_exit_node is None else ar.target_exit_node,
            "actual_exit_node": "" if ar.actual_exit_node is None else ar.actual_exit_node,
            "reroute_count": ar.reroute_count,
            "last_reroute_reason": ar.last_reroute_reason,
            "lookahead_edges": ar.lookahead_edges,
            "route_discovery_mode": ar.route_discovery_mode,
            "route_discovery_delay_ticks": ar.route_discovery_delay_ticks,
            "route_search_ticks": ar.route_search_ticks,
            "route_failure_count": ar.route_failure_count,
            "panic_level": ar.panic_level,
            "household_size": ar.household_size,
        })
    _write_atomic(run_dir / "agents.csv", agent_buf.getvalue())

    return run_dir


# load_run_from_csv
# writer: Omar
def load_run_from_csv(run_dir: Path) -> "SimulationResult":
    """Reconstruct a SimulationResult from the CSV files in run_dir.

    Gives a UserWarning if the cached schema_version differs from SCHEMA_VERSION,
    which means the results may be stale and should be re-run.
    """
    from flood_evac.models.data import AgentResult, PacketStatus, SimulationResult, TickSnapshot
    run_dir = Path(run_dir)

    with open(run_dir / "summary.csv", newline="") as f:
        summary_row = next(csv.DictReader(f))

    v = int(summary_row.get("schema_version", SCHEMA_VERSION))
    if v != SCHEMA_VERSION:
        warnings.warn(
            f"Cache schema v{v} != current v{SCHEMA_VERSION}. "
            "Results may be stale, re-run with --force-rerun.",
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

    # agent_exposure in meta.json
    agent_exposure: dict[int, int] = {}
    meta_path = run_dir / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        agent_exposure = {int(k): int(v) for k, v in meta.get("agent_exposure", {}).items()}

    # agents.csv, handle older run dirs that predate per-agent tracking
    per_agent: list[AgentResult] = []
    agents_path = run_dir / "agents.csv"
    if agents_path.exists():
        def _int_field(row: dict[str, str], key: str, default: int) -> int:
            value = row.get(key, "")
            return int(value) if value != "" else default

        def _float_field(row: dict[str, str], key: str, default: float) -> float:
            value = row.get(key, "")
            return float(value) if value != "" else default

        def _optional_int_field(row: dict[str, str], key: str) -> int | None:
            value = row.get(key, "")
            return int(value) if value != "" else None

        with open(agents_path, newline="") as f:
            for row in csv.DictReader(f):
                departure_tick = int(row["departure_tick"])
                departure_delay = _int_field(row, "departure_delay", 0)
                per_agent.append(AgentResult(
                    agent_id=int(row["agent_id"]),
                    origin_node=int(row["origin_node"]),
                    departure_tick=departure_tick,
                    arrival_tick=int(row["arrival_tick"]) if row["arrival_tick"] != "" else None,
                    status=PacketStatus[row["status"]],
                    route_length_m=float(row["route_length_m"]),
                    travel_time_sec=float(row["travel_time_sec"]) if row["travel_time_sec"] != "" else None,
                    exposure_ticks=int(row["exposure_ticks"]),
                    num_vehicles=_int_field(row, "num_vehicles", 1),
                    departure_delay=departure_delay,
                    effective_departure_tick=_int_field(
                        row,
                        "effective_departure_tick",
                        departure_tick + departure_delay,
                    ),
                    compliance_rate=_float_field(row, "compliance_rate", 1.0),
                    information_access=_float_field(row, "information_access", 1.0),
                    rerouting_willingness=_float_field(row, "rerouting_willingness", 1.0),
                    vehicle_type=row.get("vehicle_type") or "car",
                    risk_tolerance=_float_field(row, "risk_tolerance", 0.5),
                    max_flood_depth_crossable=_float_field(row, "max_flood_depth_crossable", 0.3),
                    evacuation_order_adherence=_float_field(row, "evacuation_order_adherence", 1.0),
                    local_knowledge=_float_field(row, "local_knowledge", 0.3),
                    known_exit_count=_int_field(row, "known_exit_count", 0),
                    initial_target_exit_node=_optional_int_field(row, "initial_target_exit_node"),
                    target_exit_node=_optional_int_field(row, "target_exit_node"),
                    actual_exit_node=_optional_int_field(row, "actual_exit_node"),
                    reroute_count=_int_field(row, "reroute_count", 0),
                    last_reroute_reason=row.get("last_reroute_reason") or "",
                    lookahead_edges=_int_field(row, "lookahead_edges", 0),
                    route_discovery_mode=row.get("route_discovery_mode") or "fallback_full_graph",
                    route_discovery_delay_ticks=_int_field(row, "route_discovery_delay_ticks", 0),
                    route_search_ticks=_int_field(row, "route_search_ticks", 0),
                    route_failure_count=_int_field(row, "route_failure_count", 0),
                    panic_level=_float_field(row, "panic_level", 0.2),
                    household_size=_int_field(row, "household_size", 1),
                ))

    clearance = summary_row["clearance_time"]
    mtt = summary_row["mean_travel_time"]
    
    # Parse new RQ3 fields
    gridlock_onset = _optional_int_field_from_summary(summary_row, "gridlock_onset_tick")
    max_queue_ratio = _float_field_from_summary(summary_row, "max_queue_ratio")
    
    return SimulationResult(
        snapshots=snapshots,
        clearance_time=int(clearance) if clearance not in ("", None) else None,
        total_evacuated=int(summary_row["total_evacuated"]),
        total_trapped=int(summary_row["total_trapped"]),
        mean_travel_time=float(mtt) if mtt not in ("", None) else None,
        bottleneck_edges=_parse_bottlenecks(summary_row["top_bottleneck_edges"]),
        agent_exposure=agent_exposure,
        
        # NEW RQ3 fields
        gridlock_onset_tick=gridlock_onset,
        max_queue_ratio=max_queue_ratio,
        
        per_agent=per_agent,
    )


# run_or_load 
# writer: Omar
def _write_godot_outputs(engine, run_dir: Path) -> None:
    output_config = getattr(engine, "output_config", None)
    if output_config is not None and not getattr(output_config, "write_godot", True):
        return

    frames = getattr(engine, "godot_frames", None)
    network_state = getattr(engine, "network_state", None)
    canonical = getattr(network_state, "_canonical", None)
    graph = getattr(canonical, "graph", None)

    if frames is None or graph is None:
        return

    network_payload = write_network_godot_json(
        graph,
        run_dir / "network_godot.json",
    )
    write_agent_positions_godot_json(
        frames,
        network_payload,
        run_dir / "agent_positions_godot.json",
    )


def _write_hazard_outputs(engine, config: "ScenarioConfig", run_dir: Path) -> None:
    """Write generated hazard events and compact diagnostics for this run."""
    hazard_schedule = getattr(engine, "hazard_schedule", None)
    all_events = getattr(hazard_schedule, "all_events", None)
    events = list(all_events()) if callable(all_events) else []

    network_state = getattr(engine, "network_state", None)
    canonical = getattr(network_state, "_canonical", None)
    graph = getattr(canonical, "graph", None)

    edge_to_key = {}
    if graph is not None and hasattr(graph, "edges"):
        edge_to_key = {
            int(data["edge_id"]): (int(u), int(v), int(key))
            for u, v, key, data in graph.edges(keys=True, data=True)
            if "edge_id" in data
        }

    exit_nodes = {int(node_id) for node_id in config.network.exit_node_ids}
    event_rows = []
    closed_edge_ids = set()
    exit_incident_events = []
    for event in events:
        edge_id = int(event.edge_id)
        u, v, key = edge_to_key.get(edge_id, ("", "", ""))
        incident_to_exit = u in exit_nodes or v in exit_nodes
        if incident_to_exit:
            exit_incident_events.append(edge_id)
        if str(event.impact.value) == "closed":
            closed_edge_ids.add(edge_id)
        event_rows.append({
            "edge_id": edge_id,
            "tick": int(event.tick),
            "impact": event.impact.value,
            "factor": float(event.factor),
            "u": u,
            "v": v,
            "key": key,
            "incident_to_exit": str(bool(incident_to_exit)).lower(),
        })

    event_buf = io.StringIO()
    event_fields = ["edge_id", "tick", "impact", "factor", "u", "v", "key", "incident_to_exit"]
    writer = csv.DictWriter(event_buf, fieldnames=event_fields)
    writer.writeheader()
    writer.writerows(event_rows)
    _write_atomic(run_dir / "hazard_events.csv", event_buf.getvalue())

    unreachable_origins = _unreachable_origins_after_closures(
        graph=graph,
        edge_to_key=edge_to_key,
        closed_edge_ids=closed_edge_ids,
        origin_node_ids=_scenario_origin_ids(config),
        exit_node_ids=exit_nodes,
    )

    try:
        from flood_evac.hazard.stochastic import summarize_events
        event_summary = summarize_events(events)
    except Exception:
        event_summary = {
            "events": len(events),
            "unique_edges": len({row["edge_id"] for row in event_rows}),
            "impact_counts": {},
            "first_tick": min((row["tick"] for row in event_rows), default=None),
            "last_tick": max((row["tick"] for row in event_rows), default=None),
        }

    stochastic = config.hazard.stochastic
    susceptibility_source = (
        Path(stochastic.susceptibility_source)
        if stochastic is not None else None
    )
    diagnostics = {
        **event_summary,
        "closed_edges": len(closed_edge_ids),
        "exit_incident_event_count": len(exit_incident_events),
        "exit_incident_edge_ids": sorted(set(exit_incident_events)),
        "origins_checked": len(set(_scenario_origin_ids(config))),
        "origins_unreachable_after_closures": len(unreachable_origins),
        "unreachable_origins": unreachable_origins,
        "stochastic_config": stochastic.model_dump() if stochastic is not None else None,
        "deterministic_event_count": len(config.hazard.events),
        "susceptibility_source_exists": (
            susceptibility_source.exists() if susceptibility_source is not None else None
        ),
    }
    _write_atomic(run_dir / "hazard_diagnostics.json", json.dumps(diagnostics, indent=2))


def _scenario_origin_ids(config: "ScenarioConfig") -> list[int]:
    origins = [int(entry.origin_node_id) for entry in config.demand.entries]
    for group in config.demand.generated:
        if group.mode == "weighted_nodes":
            origins.extend(int(origin.node_id) for origin in group.origins)
        elif isinstance(group.candidate_nodes, list):
            origins.extend(int(node_id) for node_id in group.candidate_nodes)
    return origins


def _unreachable_origins_after_closures(
    *,
    graph,
    edge_to_key: dict[int, tuple[int, int, int]],
    closed_edge_ids: set[int],
    origin_node_ids: list[int],
    exit_node_ids: set[int],
) -> list[int]:
    if graph is None or not hasattr(graph, "copy"):
        return []

    import networkx as nx

    patched = graph.copy()
    for edge_id in closed_edge_ids:
        edge_key = edge_to_key.get(edge_id)
        if edge_key is None:
            continue
        u, v, key = edge_key
        if patched.has_edge(u, v, key):
            patched.remove_edge(u, v, key)

    unreachable = []
    valid_exits = {exit_id for exit_id in exit_node_ids if exit_id in patched}
    for origin in sorted(set(int(node_id) for node_id in origin_node_ids)):
        if origin not in patched:
            unreachable.append(origin)
            continue
        if not any(nx.has_path(patched, origin, exit_id) for exit_id in valid_exits):
            unreachable.append(origin)
    return unreachable


# writer: Omar
def run_or_load(
    config: "ScenarioConfig",
    seed: int,
    results_dir: Path,
    scenario_name: str,
    force: bool = False,
) -> "SimulationResult":
    """Return a cached SimulationResult if one exists, otherwise run the engine and copy it.

    summary.csv passes force=True to bypass the cache and always re-run. Wallclock time is measured here and
    saved with the results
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
    _write_hazard_outputs(engine, config, run_dir)
    _write_godot_outputs(engine, run_dir)
    return result


# index.csv helpers
# writer: Omar
def append_index_row(results_dir: Path, row: dict) -> None:
    """Append a single row to results/index.csv. Creates the file and header on first call."""
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    index_path = results_dir / "index.csv"

    # Only write the header when the file is brand new (check by size and not by existence)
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


# writer: Omar
def load_index(results_dir: Path) -> list[dict]:
    """Read index.csv, deduplicating by (scenario, seed, config_hash)"""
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
