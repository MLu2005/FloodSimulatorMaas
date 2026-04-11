from __future__ import annotations

import json
from types import SimpleNamespace

import networkx as nx

from flood_evac.config.models import CapacityAddition, EmergencyLink, FloodEvent, ImpactType, InterventionConfig
from flood_evac.models.data import SimulationResult, TickSnapshot
from flood_evac.visualization.export import export_visualization_bundle
from flood_evac.visualization.schemas import EdgeStateFrameRecord, PacketStateFrameRecord


def _make_canonical():
    graph = nx.MultiDiGraph()
    graph.add_node(1, x=100.0, y=200.0)
    graph.add_node(2, x=130.0, y=240.0)
    graph.add_node(3, x=180.0, y=300.0)
    graph.add_edge(
        1,
        2,
        key=0,
        edge_id=101,
        length_m=50.0,
        ff_time_sec=5.0,
        speed_kph=36.0,
        highway="primary",
        lanes_est=1.0,
        capacity_veh_per_hour=1800.0,
    )
    graph.add_edge(
        2,
        3,
        key=0,
        edge_id=102,
        length_m=60.0,
        ff_time_sec=6.0,
        speed_kph=36.0,
        highway="secondary",
        lanes_est=2.0,
        capacity_veh_per_hour=2200.0,
    )
    graph.add_edge(
        3,
        1,
        key=0,
        length_m=70.0,
        ff_time_sec=7.0,
        speed_kph=36.0,
        highway="emergency",
        lanes_est=1.0,
        capacity_veh_per_hour=900.0,
    )
    return SimpleNamespace(graph=graph)


def _make_result() -> SimulationResult:
    return SimulationResult(
        snapshots=[
            TickSnapshot(
                tick=0,
                waiting=5,
                at_node=2,
                in_transit=3,
                in_queue=1,
                evacuated=0,
                trapped=0,
            ),
            TickSnapshot(
                tick=1,
                waiting=1,
                at_node=1,
                in_transit=4,
                in_queue=2,
                evacuated=3,
                trapped=1,
            ),
        ],
        clearance_time=None,
        total_evacuated=3,
        total_trapped=1,
    )


def test_export_visualization_bundle_writes_foundation_files(tmp_path):
    canonical = _make_canonical()
    result = _make_result()
    hazard_events = [
        FloodEvent(edge_id=101, tick=2, impact=ImpactType.CLOSED, factor=0.0),
        FloodEvent(edge_id=102, tick=4, impact=ImpactType.SPEED_REDUCTION, factor=0.5),
    ]
    intervention_schedule = {
        3: InterventionConfig(
            capacity_additions=[CapacityAddition(edge_id=101, capacity_factor=1.5)],
            closures=[102],
            contraflow_edges=[101],
            emergency_links=[
                EmergencyLink(
                    from_node=3,
                    to_node=1,
                    capacity_veh_per_hour=900,
                    speed_kph=25.0,
                )
            ],
        )
    }

    paths = export_visualization_bundle(
        canonical=canonical,
        result=result,
        scenario_id="baseline",
        seed=7,
        routing_policy="static",
        total_demand=10,
        tick_duration_sec=5.0,
        output_dir=tmp_path,
        hazard_events=hazard_events,
        intervention_schedule=intervention_schedule,
    )

    assert set(paths) == {
        "manifest",
        "run_summary",
        "network_nodes",
        "network_edges",
        "tick_metrics",
        "timeline_events",
        "edge_state_frames",
        "packet_state_frames",
    }
    for path in paths.values():
        assert path.exists()

    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    assert manifest["protocol_version"] == "0.1.0"
    assert manifest["max_tick"] == 1
    assert manifest["edge_state_encoding"] == "sparse_tick_records"
    assert manifest["packet_state_encoding"] == "full_tick_records"
    assert manifest["node_count"] == 3
    assert manifest["edge_count"] == 3
    assert manifest["tick_count"] == 2
    assert manifest["timeline_event_count"] == 6
    assert manifest["edge_frame_count"] == 0
    assert manifest["packet_frame_count"] == 0
    assert manifest["capabilities"]["edge_state_frames"] is False
    assert manifest["capabilities"]["packet_state_frames"] is False

    nodes = json.loads(paths["network_nodes"].read_text(encoding="utf-8"))
    assert [node["node_id"] for node in nodes] == [1, 2, 3]

    edges = json.loads(paths["network_edges"].read_text(encoding="utf-8"))
    assert len(edges) == 3
    assert 101 in [edge["edge_id"] for edge in edges]
    assert 102 in [edge["edge_id"] for edge in edges]
    assert any(edge["edge_id"] < 0 for edge in edges)
    assert next(edge for edge in edges if edge["edge_id"] == 101)["highway"] == "primary"

    tick_metrics = json.loads(paths["tick_metrics"].read_text(encoding="utf-8"))
    assert tick_metrics[0]["waiting"] == 5
    assert tick_metrics[0]["at_node"] == 2
    assert tick_metrics[1]["active_agents"] == 8

    timeline_events = json.loads(paths["timeline_events"].read_text(encoding="utf-8"))
    assert len(timeline_events) == 6
    assert timeline_events[0]["event_type"].startswith("hazard.")
    assert timeline_events[-1]["event_type"] == "hazard.speed_reduction"

    edge_frames = json.loads(paths["edge_state_frames"].read_text(encoding="utf-8"))
    packet_frames = json.loads(paths["packet_state_frames"].read_text(encoding="utf-8"))
    assert edge_frames == []
    assert packet_frames == []


def test_export_visualization_bundle_marks_dynamic_capabilities_when_frames_are_present(tmp_path):
    canonical = _make_canonical()
    result = _make_result()

    paths = export_visualization_bundle(
        canonical=canonical,
        result=result,
        scenario_id="baseline",
        seed=7,
        routing_policy="static",
        total_demand=10,
        tick_duration_sec=5.0,
        output_dir=tmp_path,
        edge_state_frames=[
            EdgeStateFrameRecord(
                tick=0,
                edge_id=101,
                occupancy=4,
                queue_count=1,
                speed_multiplier=1.0,
                capacity_multiplier=1.0,
                is_closed=False,
            )
        ],
        packet_state_frames=[
            PacketStateFrameRecord(
                tick=0,
                agent_id=9001,
                status="IN_TRANSIT",
                num_vehicles=3,
                current_node_id=1,
                edge_id=101,
                remaining_ticks=2.0,
            )
        ],
    )

    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    assert manifest["capabilities"]["edge_state_frames"] is True
    assert manifest["capabilities"]["packet_state_frames"] is True
    assert manifest["edge_frame_count"] == 1
    assert manifest["packet_frame_count"] == 1

    edge_frames = json.loads(paths["edge_state_frames"].read_text(encoding="utf-8"))
    packet_frames = json.loads(paths["packet_state_frames"].read_text(encoding="utf-8"))
    assert edge_frames[0]["edge_id"] == 101
    assert packet_frames[0]["agent_id"] == 9001
