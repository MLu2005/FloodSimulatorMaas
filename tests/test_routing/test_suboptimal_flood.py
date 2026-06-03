#tests for audit 4.1: flood depth drives routing

import math
import pytest

try:
    from flood_evac.routing.suboptimal import _compute_flood_penalty_factor
    from flood_evac.routing.static import StaticRouter
    _IMPORT_OK = True
except ImportError:
    _IMPORT_OK = False

pytestmark = pytest.mark.skipif(not _IMPORT_OK, reason="routing not present")

from tests.test_routing.conftest import (
    make_triangle_graph,
    make_canonical_stub,
    make_agent,
)
from flood_evac.network.state import NetworkState


# penalty math (depth vs agent crossable threshold)

def test_penalty_zero_depth_no_cost():
    agent = make_agent(agent_id=1)
    agent.max_flood_depth_crossable = 0.3
    assert _compute_flood_penalty_factor(agent, 0.0) == pytest.approx(1.0)


def test_penalty_deep_is_impassable():
    agent = make_agent(agent_id=1)
    agent.max_flood_depth_crossable = 0.3
    assert _compute_flood_penalty_factor(agent, 1.0) == math.inf


def test_penalty_shallow_is_finite_above_one():
    agent = make_agent(agent_id=1)
    agent.max_flood_depth_crossable = 0.3
    agent.risk_tolerance = 0.0
    p = _compute_flood_penalty_factor(agent, 0.15)
    assert 1.0 < p < math.inf


# depth -> speed -> routing (works on multigraph via StaticRouter)

def test_deep_flood_edge_avoided():
    #deep flood closes (0,1) via speed_multiplier, router routes around it
    g = make_triangle_graph()
    ns = NetworkState(make_canonical_stub(g))
    ns.apply_flood_depth(100, 0.6)  # edge_id 100 = (0,1)
    agent = make_agent(agent_id=1)
    route = StaticRouter().compute_route(agent, g, ns, exit_node_ids=[2])
    assert route == [0, 2]


def test_shallow_flood_edge_still_used():
    #shallow flood slows (0,1) but keeps it open, short path still chosen
    g = make_triangle_graph()
    ns = NetworkState(make_canonical_stub(g))
    ns.apply_flood_depth(100, 0.1)  # edge_id 100 = (0,1)
    agent = make_agent(agent_id=2)
    route = StaticRouter().compute_route(agent, g, ns, exit_node_ids=[2])
    assert route == [0, 1, 2]
