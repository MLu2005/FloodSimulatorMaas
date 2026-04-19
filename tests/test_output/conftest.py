"""Shared fixtures for output layer tests."""
from __future__ import annotations

from pathlib import Path

import pytest

from flood_evac.config.models import ScenarioConfig
from flood_evac.models.data import AgentResult, PacketStatus, SimulationResult, TickSnapshot


@pytest.fixture
def minimal_config(tmp_path: Path) -> ScenarioConfig:
    """Smallest valid ScenarioConfig for testing. Network paths are fake, never loaded."""
    # empty parquet files — the network is never actually read in these tests
    edges = tmp_path / "edges.parquet"
    nodes = tmp_path / "nodes.parquet"
    edges.write_bytes(b"")
    nodes.write_bytes(b"")
    return ScenarioConfig.model_validate({
        "version": 1,
        "network": {
            "edges_path": str(edges),
            "nodes_path": str(nodes),
            "exit_node_ids": [1],
        },
        "demand": {
            "entries": [
                {"origin_node_id": 0, "num_vehicles": 1, "departure_tick": 0}
            ]
        },
        "hazard": {},
        "routing": {"strategy": "static"},
        "simulation": {"max_ticks": 10, "tick_duration_sec": 1.0},
        "seed": 42,
        "behavior": {"mode": "homogeneous"},
        "interventions": {
            "capacity_additions": [],
            "emergency_links": [],
            "contraflow_edges": [],
            "closures": [],
        },
        "intervention_schedule": {},
    })


@pytest.fixture
def fake_result() -> SimulationResult:
    """Fake SimulationResult used to test writing and loading from CSV."""
    return SimulationResult(
        snapshots=[
            TickSnapshot(tick=0, waiting=5, at_node=2, in_transit=1,
                         in_queue=0, evacuated=0, trapped=0),
            TickSnapshot(tick=1, waiting=0, at_node=0, in_transit=0,
                         in_queue=0, evacuated=7, trapped=1),
        ],
        clearance_time=1,
        total_evacuated=7,
        total_trapped=1,
        mean_travel_time=12.5,
        bottleneck_edges=[3, 1, 4],
        agent_exposure={0: 2},
        per_agent=[
            AgentResult(
                agent_id=0, origin_node=0, departure_tick=0, arrival_tick=1,
                status=PacketStatus.EVACUATED, route_length_m=100.0,
                travel_time_sec=5.0, exposure_ticks=2,
            ),
            AgentResult(
                agent_id=1, origin_node=0, departure_tick=0, arrival_tick=None,
                status=PacketStatus.TRAPPED, route_length_m=0.0,
                travel_time_sec=None, exposure_ticks=0,
            ),
        ],
    )
