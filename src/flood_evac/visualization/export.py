from __future__ import annotations

import csv
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from flood_evac.config.models import FloodEvent, ImpactType, InterventionConfig
from flood_evac.models.data import SimulationResult
from flood_evac.visualization.replay.identity import EdgeIdentityRegistry
from flood_evac.visualization.schemas import (
    EdgeStateFrameRecord,
    NetworkEdgeRecord,
    NetworkNodeRecord,
    PacketStateFrameRecord,
    RunSummary,
    TickMetricsRecord,
    TickRecord,
    TimelineEventRecord,
    VisualizationArtifacts,
    VisualizationCapabilities,
    VisualizationManifest,
)


def make_run_output_dir(base_dir: str | Path = "outputs") -> Path:
    """
    Create a timestamped output directory for one run.
    Example: outputs/run_20260404_153015
    """
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(base_dir) / f"run_{timestamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "figures").mkdir(parents=True, exist_ok=True)
    return out_dir


def _to_jsonable(item: object) -> object:
    if is_dataclass(item):
        return asdict(item)
    if isinstance(item, list):
        return [_to_jsonable(value) for value in item]
    if isinstance(item, tuple):
        return [_to_jsonable(value) for value in item]
    if isinstance(item, dict):
        return {key: _to_jsonable(value) for key, value in item.items()}
    return item


def _export_json(value: object, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(_to_jsonable(value), f, indent=2)
    return output_path


def export_run_summary(summary: RunSummary, output_dir: str | Path) -> Path:
    """
    Save run summary as JSON.
    """
    output_dir = Path(output_dir)
    output_path = output_dir / "run_summary.json"
    return _export_json(summary, output_path)


def export_tick_series(records: Iterable[TickRecord], output_dir: str | Path) -> Path:
    """
    Save tick records as CSV.
    """
    output_dir = Path(output_dir)
    output_path = output_dir / "tick_series.csv"

    records = list(records)

    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "tick",
                "sim_time_s",
                "active_agents",
                "in_queue",
                "in_transit",
                "evacuated",
                "trapped",
            ],
        )
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))

    return output_path


def export_visualization_manifest(
    manifest: VisualizationManifest,
    output_dir: str | Path,
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(manifest, output_dir / "manifest.json")


def export_network_nodes(
    nodes: Sequence[NetworkNodeRecord],
    output_dir: str | Path,
    filename: str = "network_nodes.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(nodes), output_dir / filename)


def export_network_edges(
    edges: Sequence[NetworkEdgeRecord],
    output_dir: str | Path,
    filename: str = "network_edges.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(edges), output_dir / filename)


def export_tick_metrics(
    records: Sequence[TickMetricsRecord],
    output_dir: str | Path,
    filename: str = "tick_metrics.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(records), output_dir / filename)


def export_timeline_events(
    records: Sequence[TimelineEventRecord],
    output_dir: str | Path,
    filename: str = "timeline_events.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(records), output_dir / filename)


def export_edge_state_frames(
    records: Sequence[EdgeStateFrameRecord],
    output_dir: str | Path,
    filename: str = "edge_state_frames.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(records), output_dir / filename)


def export_packet_state_frames(
    records: Sequence[PacketStateFrameRecord],
    output_dir: str | Path,
    filename: str = "packet_state_frames.json",
) -> Path:
    output_dir = Path(output_dir)
    return _export_json(list(records), output_dir / filename)


def build_run_summary_from_result(
    result: SimulationResult,
    *,
    scenario_id: str,
    seed: int,
    routing_policy: str,
    total_demand: int,
    tick_duration_sec: float,
) -> RunSummary:
    """
    Convert SimulationResult into RunSummary.
    """
    clearance_time_s = None
    if result.clearance_time is not None:
        clearance_time_s = result.clearance_time * tick_duration_sec

    max_queue = 0
    if result.snapshots:
        max_queue = max(snapshot.in_queue for snapshot in result.snapshots)

    return RunSummary(
        scenario_id=scenario_id,
        seed=seed,
        routing_policy=routing_policy,
        total_demand=total_demand,
        evacuated_total=result.total_evacuated,
        trapped_total=result.total_trapped,
        clearance_time_s=clearance_time_s,
        max_queue=max_queue,
    )


def build_tick_records_from_result(
    result: SimulationResult,
    *,
    tick_duration_sec: float,
) -> list[TickRecord]:
    """
    Convert SimulationResult snapshots into TickRecord list.
    """
    records: list[TickRecord] = []

    for snapshot in result.snapshots:
        active_agents = (
            snapshot.waiting
            + snapshot.at_node
            + snapshot.in_transit
            + snapshot.in_queue
        )

        records.append(
            TickRecord(
                tick=snapshot.tick,
                sim_time_s=snapshot.tick * tick_duration_sec,
                active_agents=active_agents,
                in_queue=snapshot.in_queue,
                in_transit=snapshot.in_transit,
                evacuated=snapshot.evacuated,
                trapped=snapshot.trapped,
            )
        )

    return records


def build_tick_metrics_from_result(
    result: SimulationResult,
    *,
    tick_duration_sec: float,
) -> list[TickMetricsRecord]:
    records: list[TickMetricsRecord] = []

    for snapshot in result.snapshots:
        active_agents = (
            snapshot.waiting
            + snapshot.at_node
            + snapshot.in_transit
            + snapshot.in_queue
        )
        records.append(
            TickMetricsRecord(
                tick=snapshot.tick,
                sim_time_s=snapshot.tick * tick_duration_sec,
                waiting=snapshot.waiting,
                at_node=snapshot.at_node,
                in_transit=snapshot.in_transit,
                in_queue=snapshot.in_queue,
                active_agents=active_agents,
                evacuated=snapshot.evacuated,
                trapped=snapshot.trapped,
            )
        )

    return records


def build_network_node_records(canonical) -> list[NetworkNodeRecord]:
    records: list[NetworkNodeRecord] = []
    for node_id, attrs in canonical.graph.nodes(data=True):
        records.append(
            NetworkNodeRecord(
                node_id=int(node_id),
                x=float(attrs.get("x", 0.0)),
                y=float(attrs.get("y", 0.0)),
            )
        )
    records.sort(key=lambda record: record.node_id)
    return records


def build_network_edge_records(
    canonical,
    edge_id_by_key: Mapping[tuple[int, int, int], int] | None = None,
) -> list[NetworkEdgeRecord]:
    if edge_id_by_key is None:
        registry = EdgeIdentityRegistry()
        registry.ensure_graph(canonical.graph)
        edge_id_by_key = registry.edge_key_to_id

    records: list[NetworkEdgeRecord] = []
    for u, v, key, attrs in canonical.graph.edges(keys=True, data=True):
        edge_key = (int(u), int(v), int(key))
        edge_id = edge_id_by_key.get(edge_key)
        if edge_id is None:
            continue
        records.append(
            NetworkEdgeRecord(
                edge_id=int(edge_id),
                u=int(u),
                v=int(v),
                key=int(key),
                length_m=float(attrs.get("length_m", 0.0)),
                ff_time_sec=float(attrs.get("ff_time_sec", 0.0)),
                speed_kph=float(attrs.get("speed_kph", 0.0)),
                lanes_est=float(attrs.get("lanes_est", 0.0)),
                capacity_veh_per_hour=float(attrs.get("capacity_veh_per_hour", 0.0)),
                highway=attrs.get("highway"),
            )
        )
    records.sort(key=lambda record: (record.edge_id, record.u, record.v, record.key))
    return records


def build_timeline_events(
    hazard_events: Iterable[FloodEvent] = (),
    intervention_schedule: Mapping[int, InterventionConfig] | None = None,
) -> list[TimelineEventRecord]:
    records: list[TimelineEventRecord] = []

    for event in hazard_events:
        if event.impact == ImpactType.CLOSED:
            event_type = "hazard.edge_closed"
        elif event.impact == ImpactType.SPEED_REDUCTION:
            event_type = "hazard.speed_reduction"
        else:
            event_type = "hazard.capacity_reduction"

        records.append(
            TimelineEventRecord(
                tick=event.tick,
                source="hazard",
                event_type=event_type,
                edge_id=event.edge_id,
                factor=None if event.impact == ImpactType.CLOSED else float(event.factor),
                label=f"{event.impact.value} on edge {event.edge_id}",
            )
        )

    for tick, config in sorted((intervention_schedule or {}).items()):
        for addition in config.capacity_additions:
            records.append(
                TimelineEventRecord(
                    tick=int(tick),
                    source="intervention",
                    event_type="intervention.capacity_addition",
                    edge_id=addition.edge_id,
                    factor=float(addition.capacity_factor),
                    label=f"capacity addition on edge {addition.edge_id}",
                )
            )
        for edge_id in config.closures:
            records.append(
                TimelineEventRecord(
                    tick=int(tick),
                    source="intervention",
                    event_type="intervention.closure",
                    edge_id=int(edge_id),
                    label=f"closure on edge {edge_id}",
                )
            )
        for edge_id in config.contraflow_edges:
            records.append(
                TimelineEventRecord(
                    tick=int(tick),
                    source="intervention",
                    event_type="intervention.contraflow",
                    edge_id=int(edge_id),
                    label=f"contraflow on edge {edge_id}",
                )
            )
        for link in config.emergency_links:
            records.append(
                TimelineEventRecord(
                    tick=int(tick),
                    source="intervention",
                    event_type="intervention.emergency_link",
                    from_node=int(link.from_node),
                    to_node=int(link.to_node),
                    factor=float(link.capacity_veh_per_hour),
                    label=f"emergency link {link.from_node}->{link.to_node}",
                )
            )

    records.sort(key=lambda record: (record.tick, record.source, record.event_type, record.edge_id or -1))
    return records


def build_visualization_manifest(
    *,
    scenario_id: str,
    seed: int,
    routing_policy: str,
    tick_duration_sec: float,
    max_tick: int,
    node_count: int,
    edge_count: int,
    tick_count: int,
    timeline_event_count: int,
    edge_frame_count: int,
    packet_frame_count: int,
    has_edge_state_frames: bool,
    has_packet_state_frames: bool,
    artifacts: VisualizationArtifacts | None = None,
) -> VisualizationManifest:
    artifacts = artifacts or VisualizationArtifacts()
    capabilities = VisualizationCapabilities(
        edge_state_frames=has_edge_state_frames,
        packet_state_frames=has_packet_state_frames,
    )
    return VisualizationManifest(
        protocol_version="0.1.0",
        scenario_id=scenario_id,
        seed=seed,
        routing_policy=routing_policy,
        tick_duration_sec=tick_duration_sec,
        max_tick=max_tick,
        node_count=node_count,
        edge_count=edge_count,
        tick_count=tick_count,
        timeline_event_count=timeline_event_count,
        edge_frame_count=edge_frame_count,
        packet_frame_count=packet_frame_count,
        capabilities=capabilities,
        artifacts=artifacts,
    )


def export_result_bundle(
    result: SimulationResult,
    *,
    scenario_id: str,
    seed: int,
    routing_policy: str,
    total_demand: int,
    tick_duration_sec: float,
    output_dir: str | Path,
) -> tuple[Path, Path]:
    """
    Build RunSummary + TickRecord list from a real SimulationResult
    and export both artifacts.

    Returns:
        (summary_json_path, tick_series_csv_path)
    """
    summary = build_run_summary_from_result(
        result,
        scenario_id=scenario_id,
        seed=seed,
        routing_policy=routing_policy,
        total_demand=total_demand,
        tick_duration_sec=tick_duration_sec,
    )
    tick_records = build_tick_records_from_result(
        result,
        tick_duration_sec=tick_duration_sec,
    )

    summary_path = export_run_summary(summary, output_dir)
    tick_csv_path = export_tick_series(tick_records, output_dir)

    return summary_path, tick_csv_path


def export_visualization_bundle(
    *,
    canonical,
    result: SimulationResult,
    scenario_id: str,
    seed: int,
    routing_policy: str,
    total_demand: int,
    tick_duration_sec: float,
    output_dir: str | Path,
    hazard_events: Iterable[FloodEvent] = (),
    intervention_schedule: Mapping[int, InterventionConfig] | None = None,
    edge_state_frames: Sequence[EdgeStateFrameRecord] | None = None,
    packet_state_frames: Sequence[PacketStateFrameRecord] | None = None,
    edge_id_by_key: Mapping[tuple[int, int, int], int] | None = None,
) -> dict[str, Path]:
    output_dir = Path(output_dir)
    artifacts = VisualizationArtifacts()

    summary = build_run_summary_from_result(
        result,
        scenario_id=scenario_id,
        seed=seed,
        routing_policy=routing_policy,
        total_demand=total_demand,
        tick_duration_sec=tick_duration_sec,
    )
    tick_metrics = build_tick_metrics_from_result(
        result,
        tick_duration_sec=tick_duration_sec,
    )
    node_records = build_network_node_records(canonical)
    edge_records = build_network_edge_records(canonical, edge_id_by_key=edge_id_by_key)
    timeline_events = build_timeline_events(
        hazard_events=hazard_events,
        intervention_schedule=intervention_schedule,
    )

    edge_state_frames = list(edge_state_frames or [])
    packet_state_frames = list(packet_state_frames or [])
    max_tick = max((record.tick for record in tick_metrics), default=-1)
    manifest = build_visualization_manifest(
        scenario_id=scenario_id,
        seed=seed,
        routing_policy=routing_policy,
        tick_duration_sec=tick_duration_sec,
        max_tick=max_tick,
        node_count=len(node_records),
        edge_count=len(edge_records),
        tick_count=len(tick_metrics),
        timeline_event_count=len(timeline_events),
        edge_frame_count=len(edge_state_frames),
        packet_frame_count=len(packet_state_frames),
        has_edge_state_frames=bool(edge_state_frames),
        has_packet_state_frames=bool(packet_state_frames),
        artifacts=artifacts,
    )

    paths = {
        "manifest": export_visualization_manifest(manifest, output_dir),
        "run_summary": _export_json(summary, output_dir / artifacts.run_summary),
        "network_nodes": export_network_nodes(node_records, output_dir, artifacts.network_nodes),
        "network_edges": export_network_edges(edge_records, output_dir, artifacts.network_edges),
        "tick_metrics": export_tick_metrics(tick_metrics, output_dir, artifacts.tick_metrics),
        "timeline_events": export_timeline_events(timeline_events, output_dir, artifacts.timeline_events),
        "edge_state_frames": export_edge_state_frames(
            edge_state_frames,
            output_dir,
            artifacts.edge_state_frames,
        ),
        "packet_state_frames": export_packet_state_frames(
            packet_state_frames,
            output_dir,
            artifacts.packet_state_frames,
        ),
    }
    return paths
