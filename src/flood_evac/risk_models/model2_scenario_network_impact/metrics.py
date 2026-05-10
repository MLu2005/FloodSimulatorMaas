from __future__ import annotations

import heapq
from itertools import combinations

import numpy as np
import pandas as pd

from flood_evac.risk_models.model2_scenario_network_impact.config import ScenarioConfig


def _detect_endpoint_cols(edges: pd.DataFrame) -> tuple[str, str]:
    if {"u", "v"}.issubset(edges.columns):
        return "u", "v"
    if {"source", "target"}.issubset(edges.columns):
        return "source", "target"
    raise ValueError("edges require either (u,v) or (source,target) columns")


def _weight_column(edges: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    for col in candidates:
        if col in edges.columns:
            return col
    return None


def _build_adjacency(
    edges: pd.DataFrame,
    weight_col: str | None,
    with_closures: bool,
) -> tuple[dict[int, list[tuple[int, float]]], set[int], int]:
    src_col, dst_col = _detect_endpoint_cols(edges)
    adj: dict[int, list[tuple[int, float]]] = {}
    nodes: set[int] = set()
    edge_count = 0
    for row in edges.itertuples(index=False):
        u = int(getattr(row, src_col))
        v = int(getattr(row, dst_col))
        nodes.add(u)
        nodes.add(v)
        status = str(getattr(row, "edge_status", "open"))
        if with_closures and status == "closed":
            continue
        base_weight = float(getattr(row, weight_col)) if weight_col else 1.0
        multiplier = float(getattr(row, "travel_time_multiplier", 1.0))
        w = max(1e-9, base_weight * multiplier)
        adj.setdefault(u, []).append((v, w))
        adj.setdefault(v, []).append((u, w))
        edge_count += 1
    for n in adj:
        adj[n].sort(key=lambda t: t[0])
    return adj, nodes, edge_count


def _connected_components(adj: dict[int, list[tuple[int, float]]], nodes: set[int]) -> list[set[int]]:
    seen: set[int] = set()
    comps: list[set[int]] = []
    for start in sorted(nodes):
        if start in seen:
            continue
        stack = [start]
        comp: set[int] = set()
        seen.add(start)
        while stack:
            cur = stack.pop()
            comp.add(cur)
            for nxt, _ in adj.get(cur, []):
                if nxt in seen:
                    continue
                seen.add(nxt)
                stack.append(nxt)
        comps.append(comp)
    return comps


def _dijkstra_distance(adj: dict[int, list[tuple[int, float]]], source: int, target: int) -> float | None:
    if source == target:
        return 0.0
    pq: list[tuple[float, int]] = [(0.0, source)]
    dist: dict[int, float] = {source: 0.0}
    while pq:
        cur_d, cur = heapq.heappop(pq)
        if cur == target:
            return cur_d
        if cur_d > dist.get(cur, float("inf")):
            continue
        for nxt, weight in adj.get(cur, []):
            nd = cur_d + weight
            if nd < dist.get(nxt, float("inf")):
                dist[nxt] = nd
                heapq.heappush(pq, (nd, nxt))
    return None


def _path_inflation(
    baseline_adj: dict[int, list[tuple[int, float]]],
    scenario_adj: dict[int, list[tuple[int, float]]],
    candidate_nodes: set[int],
    max_pairs: int,
    seed: int,
) -> dict[str, float]:
    nodes = sorted(candidate_nodes)
    if len(nodes) < 2:
        return {
            "pair_count": 0,
            "reachable_pairs": 0,
            "unreachable_pairs": 0,
            "mean_inflation": float("nan"),
            "median_inflation": float("nan"),
            "max_inflation": float("nan"),
        }

    all_pairs = list(combinations(nodes, 2))
    rng = np.random.default_rng(seed)
    if len(all_pairs) > max_pairs:
        selected_idx = rng.choice(len(all_pairs), size=max_pairs, replace=False)
        pairs = [all_pairs[int(i)] for i in selected_idx]
    else:
        pairs = all_pairs

    inflations: list[float] = []
    unreachable = 0
    for u, v in pairs:
        base = _dijkstra_distance(baseline_adj, u, v)
        if base is None or base <= 0:
            continue
        sc = _dijkstra_distance(scenario_adj, u, v)
        if sc is None:
            unreachable += 1
            continue
        inflations.append(float(sc / base))

    return {
        "pair_count": int(len(pairs)),
        "reachable_pairs": int(len(inflations)),
        "unreachable_pairs": int(unreachable),
        "mean_inflation": float(np.mean(inflations)) if inflations else float("nan"),
        "median_inflation": float(np.median(inflations)) if inflations else float("nan"),
        "max_inflation": float(np.max(inflations)) if inflations else float("nan"),
    }


def compute_scenario_metrics(
    nodes: pd.DataFrame,
    edges: pd.DataFrame,
    scenario_name: str,
    scenario: ScenarioConfig,
    travel_time_column_candidates: tuple[str, ...],
    deterministic_seed: int,
) -> dict:
    weight_col = _weight_column(edges, travel_time_column_candidates)
    base_adj, base_nodes, base_edges = _build_adjacency(edges, weight_col=weight_col, with_closures=False)
    sc_adj, sc_nodes, sc_edges = _build_adjacency(edges, weight_col=weight_col, with_closures=True)

    total_nodes = int(len(nodes))
    total_edges = int(len(edges))
    impacted_nodes = int(nodes["impacted_flag"].sum())
    closed_edges = int((edges["edge_status"] == "closed").sum())
    degraded_edges = int((edges["edge_status"] == "degraded").sum())

    components = _connected_components(sc_adj, sc_nodes)
    largest_component_size = max((len(c) for c in components), default=0)

    reachability = None
    if scenario.origin_node_ids:
        origins = [int(o) for o in scenario.origin_node_ids if int(o) in sc_nodes]
        if origins:
            reachable: set[int] = set()
            for origin in origins:
                for comp in components:
                    if origin in comp:
                        reachable.update(comp)
                        break
            reachability = {
                "origin_count": int(len(origins)),
                "reachable_nodes": int(len(reachable)),
                "reachable_fraction": float(len(reachable) / max(1, total_nodes)),
            }

    path_inflation = None
    if scenario.compute_path_inflation:
        path_inflation = _path_inflation(
            baseline_adj=base_adj,
            scenario_adj=sc_adj,
            candidate_nodes=(base_nodes & sc_nodes),
            max_pairs=scenario.path_inflation_sample_pairs,
            seed=deterministic_seed,
        )

    betweenness_loss = None
    if scenario.compute_edge_betweenness_loss:
        betweenness_loss = {
            "note": "Edge betweenness loss not computed in lightweight mode (networkx unavailable)."
        }

    return {
        "scenario_name": scenario_name,
        "node_metrics": {
            "num_nodes": total_nodes,
            "num_impacted_nodes": impacted_nodes,
            "fraction_impacted_nodes": float(impacted_nodes / max(1, total_nodes)),
        },
        "edge_metrics": {
            "num_edges": total_edges,
            "num_closed_edges": closed_edges,
            "num_degraded_edges": degraded_edges,
            "fraction_closed_edges": float(closed_edges / max(1, total_edges)),
            "fraction_degraded_edges": float(degraded_edges / max(1, total_edges)),
            "fraction_network_lost_to_closure": float(closed_edges / max(1, total_edges)),
        },
        "topology_metrics": {
            "connected_components_after_closure": int(len(components)),
            "largest_component_size": int(largest_component_size),
            "largest_component_fraction": float(largest_component_size / max(1, total_nodes)),
            "scenario_graph_nodes": int(len(sc_nodes)),
            "scenario_graph_edges": int(sc_edges),
            "baseline_graph_edges": int(base_edges),
        },
        "reachability_metrics": reachability,
        "path_inflation_metrics": path_inflation,
        "betweenness_loss_metrics": betweenness_loss,
    }

