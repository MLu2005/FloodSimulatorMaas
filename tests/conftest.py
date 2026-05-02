"""
Shared pytest fixtures for the flood_evac test suite.

Provides reusable test data for config and loader tests. Fixtures are
session-scoped where safe (dicts are immutable in use), function-scoped
where file I/O is involved.

Future additions: fixtures for network, demand, routing, and simulation tests.
"""
import textwrap
import re
import uuid
from pathlib import Path

import pytest


@pytest.fixture
def valid_scenario_dict() -> dict:
    """Return a minimal valid scenario config as a Python dict.

    Contains only required fields (network, demand). Optional sections
    (hazard, routing, simulation, seed) are absent to verify defaults work.
    """
    return {
        "version": 1,
        "network": {
            "edges_path": "data/processed/canonical_edges.parquet",
            "nodes_path": "data/processed/canonical_nodes.parquet",
            "exit_node_ids": [1, 2],
        },
        "demand": {
            "entries": [
                {
                    "origin_node_id": 3,
                    "num_vehicles": 10,
                    "departure_tick": 0,
                }
            ]
        },
    }


@pytest.fixture
def tmp_path(request) -> Path:
    """Project-local replacement for pytest's tmp_path on locked-down Windows temp dirs."""
    safe_name = re.sub(r"[^A-Za-z0-9_.-]", "_", request.node.name)[:48]
    path = Path.cwd() / ".tmp" / "test_runs" / f"{safe_name}-{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=False)
    return path


@pytest.fixture
def tmp_yaml_file(tmp_path):
    """Return a helper that writes a YAML string to a temp file and returns its Path.

    Usage in tests:
        def test_something(tmp_yaml_file):
            path = tmp_yaml_file("version: 1\\nnetwork: ...")
            config = load_config(path)
    """
    def _write(content: str) -> Path:
        p = tmp_path / "scenario.yaml"
        p.write_text(textwrap.dedent(content))
        return p
    return _write
