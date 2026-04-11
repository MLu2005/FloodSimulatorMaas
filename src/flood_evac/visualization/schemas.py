from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RunSummary:
    scenario_id: str
    seed: int
    routing_policy: str
    total_demand: int
    evacuated_total: int
    trapped_total: int
    clearance_time_s: Optional[float]
    max_queue: int


@dataclass
class TickRecord:
    tick: int
    sim_time_s: float
    active_agents: int
    in_queue: int
    in_transit: int
    evacuated: int
    trapped: int


@dataclass
class VisualizationCapabilities:
    network_scene: bool = True
    tick_metrics: bool = True
    timeline_events: bool = True
    edge_state_frames: bool = False
    packet_state_frames: bool = False
    live_stream_supported: bool = False


@dataclass
class VisualizationArtifacts:
    run_summary: str = "run_summary.json"
    network_nodes: str = "network_nodes.json"
    network_edges: str = "network_edges.json"
    tick_metrics: str = "tick_metrics.json"
    timeline_events: str = "timeline_events.json"
    edge_state_frames: str = "edge_state_frames.json"
    packet_state_frames: str = "packet_state_frames.json"


@dataclass
class VisualizationManifest:
    protocol_version: str
    scenario_id: str
    seed: int
    routing_policy: str
    tick_duration_sec: float
    max_tick: int
    coordinate_system: str = "projected_xy_meters"
    edge_state_encoding: str = "sparse_tick_records"
    packet_state_encoding: str = "full_tick_records"
    node_count: int = 0
    edge_count: int = 0
    tick_count: int = 0
    timeline_event_count: int = 0
    edge_frame_count: int = 0
    packet_frame_count: int = 0
    capabilities: VisualizationCapabilities = field(default_factory=VisualizationCapabilities)
    artifacts: VisualizationArtifacts = field(default_factory=VisualizationArtifacts)


@dataclass
class NetworkNodeRecord:
    node_id: int
    x: float
    y: float


@dataclass
class NetworkEdgeRecord:
    edge_id: int
    u: int
    v: int
    key: int
    length_m: float
    ff_time_sec: float
    speed_kph: float
    lanes_est: float
    capacity_veh_per_hour: float
    highway: str | None = None


@dataclass
class TickMetricsRecord:
    tick: int
    sim_time_s: float
    waiting: int
    at_node: int
    in_transit: int
    in_queue: int
    active_agents: int
    evacuated: int
    trapped: int


@dataclass
class TimelineEventRecord:
    tick: int
    source: str
    event_type: str
    edge_id: int | None = None
    from_node: int | None = None
    to_node: int | None = None
    factor: float | None = None
    label: str | None = None


@dataclass
class EdgeStateFrameRecord:
    tick: int
    edge_id: int
    occupancy: int
    queue_count: int
    speed_multiplier: float
    capacity_multiplier: float
    is_closed: bool


@dataclass
class PacketStateFrameRecord:
    tick: int
    agent_id: int
    status: str
    num_vehicles: int
    current_node_id: int | None
    edge_id: int | None
    remaining_ticks: float | None
