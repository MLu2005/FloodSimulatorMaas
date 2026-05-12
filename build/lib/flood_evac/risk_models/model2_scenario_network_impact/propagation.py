from __future__ import annotations

from collections import deque

import pandas as pd

from flood_evac.risk_models.model2_scenario_network_impact.config import ScenarioConfig


def _build_edge_index(edges: pd.DataFrame) -> tuple[str, str, dict[int, list[tuple[int, int, float]]]]:
    if {"u", "v"}.issubset(edges.columns):
        src_col, dst_col = "u", "v"
    elif {"source", "target"}.issubset(edges.columns):
        src_col, dst_col = "source", "target"
    else:
        raise ValueError("edges require either (u,v) or (source,target) columns")

    edge_index: dict[int, list[tuple[int, int, float]]] = {}
    for row in edges[[src_col, dst_col, "edge_id", "edge_static_susceptibility"]].itertuples(index=False):
        u = int(getattr(row, src_col))
        v = int(getattr(row, dst_col))
        edge_id = int(row.edge_id)
        edge_sus = float(row.edge_static_susceptibility)
        edge_index.setdefault(u, []).append((v, edge_id, edge_sus))
        edge_index.setdefault(v, []).append((u, edge_id, edge_sus))

    for key in edge_index:
        edge_index[key].sort(key=lambda item: (item[0], item[1]))
    return src_col, dst_col, edge_index


def _propagate_signal(parent_score: float, neighbor_sus: float, edge_sus: float, scenario: ScenarioConfig) -> float:
    edge_factor = 1.0 - (scenario.edge_penalty_weight * edge_sus)
    node_factor = (1.0 - scenario.node_susceptibility_influence) + (
        scenario.node_susceptibility_influence * neighbor_sus
    )
    return float(parent_score * scenario.propagation_attenuation * max(0.0, edge_factor) * node_factor)


def propagate_impacts(
    nodes_activated: pd.DataFrame,
    edges: pd.DataFrame,
    scenario: ScenarioConfig,
) -> tuple[pd.DataFrame, dict]:
    """Propagate activation through the graph using transparent scenario rules."""
    out = nodes_activated.copy()
    out["node_id"] = out["node_id"].astype(int)
    out["node_static_susceptibility"] = out["node_static_susceptibility"].astype(float).clip(0.0, 1.0)

    _, _, edge_index = _build_edge_index(edges)
    node_order = out["node_id"].tolist()
    node_to_idx = {nid: i for i, nid in enumerate(node_order)}

    impact = out["initial_impact_score"].astype(float).clip(0.0, 1.0).to_numpy(copy=True)
    first_step = [0 if flag == 1 else -1 for flag in out["initial_activation_flag"].astype(int).tolist()]
    upstream_sum = [0.0] * len(out)
    upstream_max = [0.0] * len(out)
    upstream_count = [0] * len(out)

    activation_counts_by_step: dict[str, int] = {
        "0": int(out["initial_activation_flag"].sum()),
    }

    if scenario.propagation_mode == "threshold_cascade":
        frontier = {int(nid) for nid, flag in zip(out["node_id"], out["initial_activation_flag"]) if int(flag) == 1}
        for step in range(1, scenario.max_propagation_steps + 1):
            next_frontier: set[int] = set()
            for node_id in sorted(frontier):
                idx = node_to_idx[node_id]
                parent_score = float(impact[idx])
                for neighbor_id, _, edge_sus in edge_index.get(node_id, []):
                    n_idx = node_to_idx.get(neighbor_id)
                    if n_idx is None:
                        continue
                    neighbor_sus = float(out.iloc[n_idx]["node_static_susceptibility"])
                    candidate = _propagate_signal(parent_score, neighbor_sus, edge_sus, scenario)
                    if candidate < scenario.cascade_activation_threshold:
                        continue
                    if neighbor_sus < scenario.propagation_susceptibility_threshold:
                        continue
                    if candidate <= impact[n_idx] + scenario.diffusion_min_increment:
                        continue
                    impact[n_idx] = candidate
                    upstream_sum[n_idx] += candidate
                    upstream_max[n_idx] = max(upstream_max[n_idx], candidate)
                    upstream_count[n_idx] += 1
                    if first_step[n_idx] < 0:
                        first_step[n_idx] = step
                    next_frontier.add(neighbor_id)
            activation_counts_by_step[str(step)] = int(len(next_frontier))
            if not next_frontier:
                break
            frontier = next_frontier
    else:
        q: deque[tuple[int, int]] = deque(
            (int(nid), 0) for nid, flag in zip(out["node_id"], out["initial_activation_flag"]) if int(flag) == 1
        )
        while q:
            node_id, depth = q.popleft()
            if depth >= scenario.max_propagation_steps:
                continue
            idx = node_to_idx[node_id]
            parent_score = float(impact[idx])
            next_depth = depth + 1
            for neighbor_id, _, edge_sus in edge_index.get(node_id, []):
                n_idx = node_to_idx.get(neighbor_id)
                if n_idx is None:
                    continue
                neighbor_sus = float(out.iloc[n_idx]["node_static_susceptibility"])
                if neighbor_sus < scenario.propagation_susceptibility_threshold:
                    continue
                candidate = _propagate_signal(parent_score, neighbor_sus, edge_sus, scenario)
                if candidate <= impact[n_idx] + scenario.diffusion_min_increment:
                    continue
                impact[n_idx] = candidate
                upstream_sum[n_idx] += candidate
                upstream_max[n_idx] = max(upstream_max[n_idx], candidate)
                upstream_count[n_idx] += 1
                if first_step[n_idx] < 0:
                    first_step[n_idx] = next_depth
                q.append((neighbor_id, next_depth))
                key = str(next_depth)
                activation_counts_by_step[key] = activation_counts_by_step.get(key, 0) + 1

    out["propagated_impact_score"] = pd.Series(impact, index=out.index).clip(lower=0.0, upper=1.0)
    out["propagation_hop_depth"] = pd.Series(first_step, index=out.index).astype(int)
    out["upstream_contrib_sum"] = pd.Series(upstream_sum, index=out.index).astype(float)
    out["upstream_contrib_max"] = pd.Series(upstream_max, index=out.index).astype(float)
    out["upstream_contrib_count"] = pd.Series(upstream_count, index=out.index).astype(int)
    out["propagation_mode"] = scenario.propagation_mode

    diag = {
        "propagation_mode": scenario.propagation_mode,
        "activation_counts_by_step": activation_counts_by_step,
        "propagated_score_summary": {
            "min": float(out["propagated_impact_score"].min()),
            "max": float(out["propagated_impact_score"].max()),
            "mean": float(out["propagated_impact_score"].mean()),
            "median": float(out["propagated_impact_score"].median()),
        },
        "activated_after_propagation": int((out["propagated_impact_score"] >= scenario.node_impact_threshold).sum()),
    }
    return out, diag
