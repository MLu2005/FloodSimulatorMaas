#tests for audit 3.1: per-agent known subgraph (topological knowledge)

import pytest

try:
    from flood_evac.routing.knowledge import (
        is_arterial,
        stable_unit_hash,
        agent_knows_edge,
        ARTERIAL_HIGHWAYS,
    )
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="knowledge helper not present")

from tests.test_routing.conftest import make_agent


# is_arterial

def test_arterial_true_for_through_roads():
    for hw in ["motorway", "trunk", "primary", "secondary"]:
        assert is_arterial(hw) is True


def test_arterial_true_for_links():
    for hw in ["motorway_link", "trunk_link", "primary_link", "secondary_link"]:
        assert is_arterial(hw) is True


def test_arterial_false_for_minor_roads():
    for hw in ["tertiary", "residential", "living_street", "unclassified", "busway"]:
        assert is_arterial(hw) is False


def test_arterial_handles_list_value():
    # OSM multi-tag: arterial if ANY element is arterial
    assert is_arterial(["unclassified", "primary"]) is True
    assert is_arterial(["unclassified", "residential"]) is False


def test_arterial_handles_missing():
    assert is_arterial(None) is False


# stable_unit_hash

def test_hash_in_unit_range():
    for aid in range(20):
        for eid in range(20):
            h = stable_unit_hash(aid, eid)
            assert 0.0 <= h < 1.0


def test_hash_deterministic():
    assert stable_unit_hash(3, 7) == stable_unit_hash(3, 7)


def test_hash_varies_by_edge():
    vals = {stable_unit_hash(1, e) for e in range(50)}
    assert len(vals) > 1


# agent_knows_edge

def test_full_knowledge_knows_minor_road():
    agent = make_agent(agent_id=1)
    agent.local_knowledge = 1.0
    assert agent_knows_edge(agent, {"highway": "residential", "edge_id": 5}) is True


def test_zero_knowledge_unknown_minor_but_knows_arterial():
    agent = make_agent(agent_id=1)
    agent.local_knowledge = 0.0
    assert agent_knows_edge(agent, {"highway": "residential", "edge_id": 5}) is False
    assert agent_knows_edge(agent, {"highway": "primary", "edge_id": 6}) is True
