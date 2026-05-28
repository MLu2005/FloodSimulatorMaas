from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd

from flood_evac.config.loader import ScenarioLoader
from flood_evac.config.models import ScenarioConfig


def _scenario_paths() -> list[Path]:
    return sorted(Path("scenarios").rglob("*.yaml"))


@lru_cache(maxsize=None)
def _node_ids(path: str) -> set[int]:
    nodes = pd.read_parquet(path, columns=["node_id"])
    return set(nodes["node_id"].astype(int).tolist())


@lru_cache(maxsize=None)
def _edge_ids(path: str) -> set[int]:
    edges = pd.read_parquet(path, columns=["edge_id"])
    return set(edges["edge_id"].astype(int).tolist())


def _demand_origin_ids(config: ScenarioConfig) -> set[int]:
    origins = {entry.origin_node_id for entry in config.demand.entries}
    for generated in config.demand.generated:
        origins.update(origin.node_id for origin in generated.origins)
        if isinstance(generated.candidate_nodes, list):
            origins.update(generated.candidate_nodes)
    return origins


def _configured_edge_ids(config: ScenarioConfig) -> set[int]:
    edge_ids = {event.edge_id for event in config.hazard.events}
    edge_ids.update(capacity.edge_id for capacity in config.interventions.capacity_additions)
    edge_ids.update(config.interventions.contraflow_edges)
    edge_ids.update(config.interventions.closures)
    for scheduled in config.intervention_schedule.values():
        edge_ids.update(capacity.edge_id for capacity in scheduled.capacity_additions)
        edge_ids.update(scheduled.contraflow_edges)
        edge_ids.update(scheduled.closures)
    return edge_ids


def test_active_scenarios_load_and_reference_current_graph() -> None:
    paths = _scenario_paths()
    assert paths, "No active scenario YAML files found"

    failures: list[str] = []
    for path in paths:
        config = ScenarioLoader.load(path)
        nodes_path = Path(config.network.nodes_path)
        edges_path = Path(config.network.edges_path)
        if not nodes_path.exists():
            failures.append(f"{path}: missing nodes_path {nodes_path}")
            continue
        if not edges_path.exists():
            failures.append(f"{path}: missing edges_path {edges_path}")
            continue

        node_ids = _node_ids(str(nodes_path))
        edge_ids = _edge_ids(str(edges_path))

        missing_exits = sorted(set(config.network.exit_node_ids) - node_ids)
        if missing_exits:
            failures.append(f"{path}: missing exit nodes {missing_exits[:20]}")

        missing_origins = sorted(_demand_origin_ids(config) - node_ids)
        if missing_origins:
            failures.append(f"{path}: missing origin nodes {missing_origins[:20]}")

        missing_edges = sorted(_configured_edge_ids(config) - edge_ids)
        if missing_edges:
            failures.append(f"{path}: missing configured edge ids {missing_edges[:20]}")

        if config.hazard.stochastic is not None:
            source = Path(config.hazard.stochastic.susceptibility_source)
            if not source.exists():
                failures.append(f"{path}: missing stochastic susceptibility source {source}")
            if config.hazard.stochastic.max_events is None:
                failures.append(f"{path}: stochastic hazard is uncapped")

    assert not failures, "\n".join(failures)

