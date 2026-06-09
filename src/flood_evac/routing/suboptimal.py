"""
The K-Shortest Path Router for Behavioral Suboptimality

Contributor: Michael- aligned this router with the shared local-knowledge,
information-access, and information-lag routing model.

This router extends the static routing concept by computing multiple candidate
paths and selecting one based on agent behavioral traits. This models real-world
behaviors where agents may intentionally or unintentionally choose suboptimal routes.

Key behavioral influences:
- risk_tolerance: Affects willingness to use flooded shortcuts
- panic_level: Higher panic leads to less rational path selection
- local_knowledge: May prefer familiar routes over shortest
- evacuation_order_adherence: Affects trust in official recommendations

#Written by Alexander
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import networkx as nx

if TYPE_CHECKING:
    from flood_evac.models.data import Agent
    from flood_evac.network.state import NetworkState


DEFAULT_K_PATHS = 5
FLOOD_RISK_PENALTY_WEIGHT = 2.0
PANIC_ROUTE_RANDOMNESS = 0.3


def _compute_suboptimality_factor(agent: "Agent") -> float:
    """
    ===== APPROVAL REQUIRED - SUBOPTIMALITY FACTOR CALCULATION =====
    
    Compute the suboptimality factor that biases path selection.
    
    DEPENDENCY: This function uses multiple agent traits:
      - risk_tolerance (Phase 1)
      - panic_level (Phase 2)  
      - local_knowledge (Phase 2)
    
    The suboptimality factor determines how much the agent deviates from
    pure shortest-path routing:
      - 0.0: Always choose shortest path (fully rational)
      - 0.3: Mostly optimal, occasionally picks longer paths
      - 0.5: Neutral selection among top K paths
      - 0.8+: Prefers unfamiliar routes, longer detours
    
    CALCULATION:
      suboptimality = base_tendency + risk_bonus + panic_penalty + knowledge_factor
      
    Where:
      - base_tendency = 0.1 (small baseline deviation)
      - risk_bonus = risk_tolerance * 0.3 (risk-tolerant agents explore more)
      - panic_penalty = panic_level * PANIC_ROUTE_RANDOMNESS (panic causes irrational choices)
      - knowledge_factor = local_knowledge * 0.2 (local knowledge enables better alternatives)
    """
    base_tendency = 0.1
    
    risk_bonus = agent.risk_tolerance * 0.3
    
    panic_penalty = agent.panic_level * PANIC_ROUTE_RANDOMNESS
    
    knowledge_factor = agent.local_knowledge * 0.2
    
    suboptimality = base_tendency + risk_bonus + panic_penalty + knowledge_factor
    return max(0.0, min(1.0, suboptimality))


def _compute_flood_penalty_factor(
    agent: "Agent",
    edge_flood_depth: float,
) -> float:
    """
    ===== APPROVAL REQUIRED - FLOOD PENALTY CALCULATION =====
    
    Compute the penalty factor for traversing a flooded edge.
    
    DEPENDENCY: Uses max_flood_depth_crossable (Phase 1)
    
    Logic:
      - If flood depth > agent's max crossable depth: penalty = infinity (impassable)
      - Otherwise, penalty scales with risk tolerance:
        * Risk-averse (low risk_tolerance): Higher penalty for any flood
        * Risk-tolerant (high risk_tolerance): Lower penalty
    
    Returns:
      - 1.0: No flood or no risk
      - >1.0: Flood penalty multiplier for edge cost
      - inf: Edge is impassable for this agent
    """
    if edge_flood_depth <= 0:
        return 1.0
    
    if edge_flood_depth > agent.max_flood_depth_crossable:
        return math.inf
    
    max_penalty = FLOOD_RISK_PENALTY_WEIGHT
    
    risk_adjusted_penalty = max_penalty * (1.0 - agent.risk_tolerance)
    
    depth_ratio = edge_flood_depth / agent.max_flood_depth_crossable
    final_penalty = 1.0 + risk_adjusted_penalty * depth_ratio
    
    return final_penalty


def _find_k_shortest_paths(
    agent: "Agent",
    graph: nx.MultiDiGraph,
    network_state: "NetworkState",
    exit_node_ids: list[int],
    k: int = DEFAULT_K_PATHS,
) -> list[list[int]]:
    """
    Find K shortest simple paths from agent's current node to any exit.
    
    Uses NetworkX's shortest_simple_paths which implements Yen's algorithm
    for finding K-shortest-loopless paths.
    
    Returns:
      List of paths, sorted by increasing cost (shortest first)
      Empty list if no paths exist
    """
    if agent.current_node_id is None:
        return []
    
    # Information lag (audit 3.2): lagged agent routes on a stale snapshot.
    states = network_state.lagged_states(getattr(agent, "information_lag_ticks", 0))
    reversed_graph = graph.reverse(copy=False)
    # Closure perception is gated by information_access, same as the static and
    # congestion routers, so only the routing *strategy* differs across routers
    # (RQ2 fairness). At information_access=1.0 the agent sees every closure
    # (back-compat).
    rng = random.Random(agent.agent_id)

    def path_cost(path: list[int]) -> float:
        """Calculate cost of a path using agent's trait-influenced cost function"""
        if len(path) < 2:
            return math.inf

        from flood_evac.routing.knowledge import agent_knows_edge

        total_cost = 0.0
        for i in range(len(path) - 1):
            u, v = path[i], path[i + 1]

            best_cost = math.inf
            for key, attrs in graph[v].get(u, {}).items():
                # Topological knowledge: skip edges the agent does not know
                if not agent_knows_edge(agent, attrs):
                    continue
                ff_time = attrs.get("ff_time_sec", math.inf)

                state_key = (v, u, key)
                state = states.get(state_key)

                if state is None:
                    edge_cost = math.inf
                elif state.speed_multiplier == 0.0:
                    # Closed edge, perception gated by information_access: with
                    # prob information_access the agent sees the closure (inf),
                    # otherwise it is blind and treats the road as drivable at
                    # free-flow (still applying any flood-depth penalty).
                    if rng.random() < agent.information_access:
                        edge_cost = math.inf
                    else:
                        flood_penalty = _compute_flood_penalty_factor(agent, state.flood_depth_m)
                        edge_cost = ff_time * flood_penalty
                else:
                    base_edge_time = ff_time / state.speed_multiplier

                    # depth lives on EdgeState now, graph attrs never carried it
                    flood_depth = state.flood_depth_m
                    flood_penalty = _compute_flood_penalty_factor(agent, flood_depth)

                    edge_cost = base_edge_time * flood_penalty

                best_cost = min(best_cost, edge_cost)
            
            if best_cost == math.inf:
                return math.inf
            
            total_cost += best_cost
        
        return total_cost
    
    try:
        sources = set(exit_node_ids)
        
        all_paths = []
        
        for exit_node in sources:
            try:
                for path in nx.shortest_simple_paths(reversed_graph, exit_node, agent.current_node_id):
                    reversed_path = list(reversed(path))
                    
                    cost = path_cost(reversed_path)
                    if cost < math.inf:
                        all_paths.append((cost, reversed_path))
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                continue
        
        all_paths.sort(key=lambda x: x[0])
        return [path for cost, path in all_paths[:k] if cost < math.inf]
        
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return []


def _select_path_biased(
    paths: list[list[int]],
    agent: "Agent",
    rng: random.Random,
) -> list[int]:
    """
    ===== APPROVAL REQUIRED - BIASED PATH SELECTION =====
    
    Select a path from the K candidates based on agent behavioral traits.
    
    DEPENDENCY: Uses computed suboptimality_factor from _compute_suboptimality_factor()
    
    SELECTION LOGIC:
      1. If suboptimality == 0 or only one path: Return shortest (index 0)
      2. Otherwise, compute selection weights:
         - Base weight inversely proportional to cost
         - Boosted by suboptimality_factor
         - More suboptimal agents have flatter weight distribution
       
    WEIGHT FORMULA:
      w_i = (1 / cost_i) ^ suboptimality_factor
      
    This means:
      - Low suboptimality: Strong preference for lowest cost
      - High suboptimality: Weights become more similar (nearly uniform)
    """
    if not paths:
        return []
    
    if len(paths) == 1 or agent.risk_tolerance < 0.05:
        return paths[0]
    
    subopt_factor = _compute_suboptimality_factor(agent)
    
    if subopt_factor == 0:
        return paths[0]
    
    def compute_cost(path: list[int]) -> float:
        if len(path) < 2:
            return 0.0
        return len(path)
    
    costs = [compute_cost(p) for p in paths]
    
    weights = []
    for cost in costs:
        if cost <= 0:
            weight = float('inf')
        else:
            weight = (1.0 / cost) ** subopt_factor
        weights.append(weight)
    
    total_weight = sum(weights)
    if total_weight == 0 or math.isinf(total_weight):
        return paths[0]
    
    probabilities = [w / total_weight for w in weights]
    
    roll = rng.random()
    cumulative = 0.0
    for i, prob in enumerate(probabilities):
        cumulative += prob
        if roll < cumulative:
            return paths[i]
    
    return paths[0]


class KShortestPathRouter:
    """
    Router that computes K shortest paths and selects one based on agent traits.
    
    This implements the behavioral suboptimality approach from agents.md,
    where different agent types (based on their behavioral traits) have
    different probabilities of choosing non-shortest paths.
    
    KEY BEHAVIORAL INFLUENCES:
      - risk_tolerance: Affects willingness to use flooded shortcuts
      - max_flood_depth_crossable: Sets threshold for acceptable flood depth
      - panic_level: Higher = less rational path selection
      - local_knowledge: May prefer familiar routes over shortest
    
    ARGS:
        k_paths: Number of candidate paths to compute (default 5)
    """

    def __init__(self, k_paths: int = DEFAULT_K_PATHS) -> None:
        self._k = k_paths

    def compute_route(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        exit_node_ids: list[int],
    ) -> list[int]:
        """
        Compute a route using K-Shortest Paths with behavioral bias.
        
        DEPENDENCY CHAIN:
          1. Find K candidate paths using Yen-shortest-simple-paths
          2. Compute suboptimality_factor from agent traits (risk_tolerance, panic_level)
          3. Apply biased selection based on suboptimality factor
        """
        if agent.current_node_id is None:
            return []
        
        rng = random.Random(agent.agent_id)
        
        paths = _find_k_shortest_paths(
            agent=agent,
            graph=graph,
            network_state=network_state,
            exit_node_ids=exit_node_ids,
            k=self._k,
        )
        
        if not paths:
            return []
        
        selected_path = _select_path_biased(paths, agent, rng)
        
        return selected_path

    def should_reroute(
        self,
        agent: "Agent",
        graph: nx.MultiDiGraph,
        network_state: "NetworkState",
        current_tick: int,
    ) -> bool:
        """
        Check if the agent should recompute their route.
        
        For K-Shortest-Path router, we trigger rerouting based on:
          - Panic level: High panic agents are more likely to reconsider
          - Risk tolerance: Risk-tolerant agents may seek better options
        
        Note: Unlike AdaptiveRouter, this doesn't auto-reroute on interval.
        Decision is purely based on agent state changes or random reconsideration
        for high-panic agents.
        """
        if agent.current_node_id is None:
            return False
        
        if agent.panic_level > 0.5:
            rng = random.Random(agent.agent_id + current_tick)
            if rng.random() < agent.panic_level * 0.2:
                return True
        
        if agent.risk_tolerance > 0.6:
            rng = random.Random(agent.agent_id + current_tick)
            if rng.random() < (agent.risk_tolerance - 0.6) * 0.5:
                return True
        
        return False
