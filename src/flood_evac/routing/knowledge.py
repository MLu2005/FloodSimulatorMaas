"""
Per-agent topological knowledge

Contributor: Michael - per-agent local road knowledge model.

Real evacuees do not know every side street in the city. They know the big
through-roads (arterials) plus some of their own neighborhood streets. This
module decides which edges an agent "knows" so routers can restrict path
choice to the agent's known subgraph instead of the whole graph.

Two parts:
- is_arterial: a road class everyone knows (motorway/trunk/primary/secondary)
- agent_knows_edge: arterial OR a deterministic per-(agent, edge) roll under
  the agent's local_knowledge

local_knowledge = 1.0 -> knows everything (old behavior).
local_knowledge = 0.0 -> knows arterials only.
"""
from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from flood_evac.models.data import Agent


# Road classes every local knows. Minor roads (tertiary, residential,
# living_street, unclassified, busway) are NOT arterials.
ARTERIAL_HIGHWAYS = frozenset({
    "motorway", "trunk", "primary", "secondary",
    "motorway_link", "trunk_link", "primary_link", "secondary_link",
})


# writer: Omar
def is_arterial(highway_value: Any) -> bool:
    """True if the edge is an arterial road class

    highway_value may be a str, a list of str (OSM multi-tag), or None.
    A list counts as arterial if ANY element is arterial.
    """
    if highway_value is None:
        return False
    if isinstance(highway_value, (list, tuple, set)):
        return any(h in ARTERIAL_HIGHWAYS for h in highway_value)
    return highway_value in ARTERIAL_HIGHWAYS


# writer: Omar
def stable_unit_hash(agent_id: int, edge_id: int) -> float:
    """Deterministic value in [0, 1) for an (agent, edge) pair

    Uses md5 so it is stable across processes. Python builtin hash() is salted
    per run, so we do not use it. Same agent always gets the same roll for the
    same edge, so the agent's known minor roads do not flicker between ticks.
    """
    raw = f"{agent_id}:{edge_id}".encode()
    digest = hashlib.md5(raw).hexdigest()
    # take 8 hex chars (32 bits) and scale to [0, 1)
    return int(digest[:8], 16) / 0x100000000


# writer: Omar
def agent_knows_edge(agent: "Agent", edge_attrs: dict) -> bool:
    """Does this agent know this edge as a usable route?

    Arterials are always known. Minor roads are known if the stable per-edge
    roll is below the agent's local_knowledge. Arterial check is first so
    arterials are known regardless of local_knowledge.
    """
    local_knowledge = getattr(agent, "local_knowledge", 1.0)
    if local_knowledge >= 1.0:
        return True
    if is_arterial(edge_attrs.get("highway")):
        return True
    edge_id = edge_attrs.get("edge_id")
    if edge_id is None:
        # no id to roll on: treat as known to avoid spurious blocking
        return True
    return stable_unit_hash(int(agent.agent_id), int(edge_id)) < local_knowledge
