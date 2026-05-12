from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib
import pandas as pd

from flood_evac.risk_models.base.io import read_edges, read_nodes, require_columns, resolve_existing_path, write_json, write_scores
from flood_evac.risk_models.base.spatial import nearest_geometry_info, parse_geometry_series
from flood_evac.risk_models.model2_scenario_network_impact.config import Model2Config

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def _safe_parse_geometry_series(series: pd.Series) -> list[object] | None:
    try:
        return parse_geometry_series(series)
    except Exception:
        return None


@dataclass(frozen=True)
class LoadedInputs:
    nodes: pd.DataFrame
    edges: pd.DataFrame
    model1_nodes: pd.DataFrame
    model1_edges: pd.DataFrame
    water: pd.DataFrame | None
    nodes_path: Path
    edges_path: Path
    model1_nodes_path: Path
    model1_edges_path: Path
    water_path: Path | None


def _resolve_optional_path(candidates: tuple[str, ...]) -> Path | None:
    for candidate in candidates:
        p = Path(candidate)
        if p.exists():
            return p
    return None


def _detect_endpoint_cols(edges: pd.DataFrame) -> tuple[str, str]:
    if {"u", "v"}.issubset(edges.columns):
        return "u", "v"
    if {"source", "target"}.issubset(edges.columns):
        return "source", "target"
    raise ValueError("edges must contain either (u,v) or (source,target) columns")


def load_inputs(cfg: Model2Config) -> LoadedInputs:
    nodes_path = resolve_existing_path(cfg.node_input_candidates)
    edges_path = resolve_existing_path(cfg.edge_input_candidates)
    model1_nodes_path = resolve_existing_path(cfg.model1_nodes_input_candidates)
    model1_edges_path = resolve_existing_path(cfg.model1_edges_input_candidates)
    water_path = _resolve_optional_path(cfg.water_input_candidates)

    nodes = read_nodes(nodes_path)
    edges = read_edges(edges_path)
    model1_nodes = pd.read_parquet(model1_nodes_path)
    model1_edges = pd.read_parquet(model1_edges_path)
    water = pd.read_parquet(water_path) if water_path else None

    return LoadedInputs(
        nodes=nodes,
        edges=edges,
        model1_nodes=model1_nodes,
        model1_edges=model1_edges,
        water=water,
        nodes_path=nodes_path,
        edges_path=edges_path,
        model1_nodes_path=model1_nodes_path,
        model1_edges_path=model1_edges_path,
        water_path=water_path,
    )


def validate_inputs(loaded: LoadedInputs) -> None:
    require_columns(loaded.nodes, ["node_id"], "nodes")
    if "geometry" not in loaded.nodes.columns and not {"x", "y"}.issubset(loaded.nodes.columns):
        raise ValueError("nodes must contain either geometry or both x and y")

    require_columns(loaded.edges, ["edge_id"], "edges")
    _detect_endpoint_cols(loaded.edges)
    if loaded.edges["edge_id"].duplicated().any():
        raise ValueError("edges contains duplicate edge_id values")

    require_columns(loaded.model1_nodes, ["node_id", "susceptibility_score"], "model1_nodes")
    require_columns(loaded.model1_edges, ["edge_id", "susceptibility_score"], "model1_edges")
    if loaded.model1_nodes["node_id"].duplicated().any():
        raise ValueError("model1_nodes contains duplicate node_id values")
    if loaded.model1_edges["edge_id"].duplicated().any():
        raise ValueError("model1_edges contains duplicate edge_id values")

    if "distance_to_water" not in loaded.model1_nodes.columns or "nearest_water_type" not in loaded.model1_nodes.columns:
        if loaded.water is None:
            raise ValueError(
                "model1_nodes missing distance_to_water/nearest_water_type and no water layer is available for fallback"
            )
        require_columns(loaded.water, ["geometry"], "water")


def _derive_water_fields_from_layer(nodes: pd.DataFrame, water: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    if "geometry" in nodes.columns:
        node_geoms = parse_geometry_series(nodes["geometry"])
    elif {"x", "y"}.issubset(nodes.columns):
        from shapely.geometry import Point

        node_geoms = [Point(float(x), float(y)) for x, y in zip(nodes["x"], nodes["y"])]
    else:
        raise ValueError("nodes require geometry or x/y to derive water distance fields")

    water_geoms = parse_geometry_series(water["geometry"])
    if "waterway" in water.columns:
        water_types = water["waterway"].fillna("unknown").astype(str).str.lower().tolist()
    elif "natural" in water.columns:
        water_types = water["natural"].fillna("unknown").astype(str).str.lower().tolist()
    else:
        water_types = ["unknown"] * len(water)

    dists, types = nearest_geometry_info(node_geoms, water_geoms, water_types)
    return pd.Series(dists), pd.Series(types).fillna("unknown")


def build_model2_inputs(loaded: LoadedInputs) -> tuple[pd.DataFrame, pd.DataFrame]:
    nodes = loaded.nodes.copy()
    edges = loaded.edges.copy()
    model1_nodes = loaded.model1_nodes.copy()
    model1_edges = loaded.model1_edges.copy()

    model1_nodes = model1_nodes.rename(columns={"susceptibility_score": "node_static_susceptibility"})
    model1_edges = model1_edges.rename(columns={"susceptibility_score": "edge_static_susceptibility"})

    if "distance_to_water" not in model1_nodes.columns or "nearest_water_type" not in model1_nodes.columns:
        assert loaded.water is not None
        dists, types = _derive_water_fields_from_layer(nodes, loaded.water)
        model1_nodes["distance_to_water"] = dists
        model1_nodes["nearest_water_type"] = types

    node_keep = ["node_id", "node_static_susceptibility", "distance_to_water", "nearest_water_type"]
    if "depression_flag" in model1_nodes.columns:
        node_keep.append("depression_flag")
    nodes_m = nodes.merge(model1_nodes[node_keep], on="node_id", how="inner")
    if len(nodes_m) != len(nodes):
        missing = int(len(nodes) - len(nodes_m))
        raise ValueError(f"{missing} nodes are missing Model 1 node susceptibility rows")

    edges_m = edges.merge(
        model1_edges[["edge_id", "edge_static_susceptibility"]],
        on="edge_id",
        how="inner",
    )
    if len(edges_m) != len(edges):
        missing = int(len(edges) - len(edges_m))
        raise ValueError(f"{missing} edges are missing Model 1 edge susceptibility rows")

    nodes_m["node_static_susceptibility"] = nodes_m["node_static_susceptibility"].astype(float).fillna(0.0).clip(0.0, 1.0)
    nodes_m["distance_to_water"] = nodes_m["distance_to_water"].astype(float).fillna(float(nodes_m["distance_to_water"].max()))
    nodes_m["nearest_water_type"] = nodes_m["nearest_water_type"].fillna("unknown").astype(str)
    if "depression_flag" in nodes_m.columns:
        nodes_m["depression_flag"] = nodes_m["depression_flag"].fillna(0).astype(int)

    edges_m["edge_static_susceptibility"] = (
        edges_m["edge_static_susceptibility"].astype(float).fillna(0.0).clip(0.0, 1.0)
    )
    return nodes_m, edges_m


def write_outputs(
    nodes_all: pd.DataFrame,
    edges_all: pd.DataFrame,
    scenario_metrics: dict,
    diagnostics: dict,
    metadata: dict,
    cfg: Model2Config,
) -> dict[str, str]:
    out_dir = Path(cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    nodes_path = write_scores(nodes_all, out_dir / "nodes_scenario_impact.parquet")
    edges_path = write_scores(edges_all, out_dir / "edges_scenario_impact.parquet")
    scenario_metrics_path = write_json(scenario_metrics, out_dir / "scenario_metrics.json")
    diagnostics_path = write_json(diagnostics, out_dir / "diagnostics.json")
    metadata_path = write_json(metadata, out_dir / "metadata.json")

    out = {
        "nodes": str(nodes_path),
        "edges": str(edges_path),
        "scenario_metrics": str(scenario_metrics_path),
        "diagnostics": str(diagnostics_path),
        "metadata": str(metadata_path),
    }
    if cfg.export_geojson:
        out["nodes_geojson"] = str(_write_nodes_geojson(nodes_all, out_dir / "nodes_scenario_impact.geojson"))
        out["edges_geojson"] = str(_write_edges_geojson(edges_all, out_dir / "edges_scenario_impact.geojson"))
    if cfg.export_preview_png:
        out["preview_nodes"] = str(_write_nodes_preview(nodes_all, out_dir / "preview_nodes_scenario_impact.png", cfg))
        out["preview_edges"] = str(_write_edges_preview(edges_all, out_dir / "preview_edges_scenario_impact.png", cfg))
        out.update(_write_per_scenario_maps(nodes_all, edges_all, out_dir, cfg))
    return out


def _write_nodes_geojson(nodes: pd.DataFrame, out_path: Path) -> Path:
    try:
        from shapely.geometry import Point, mapping
    except Exception as exc:
        raise RuntimeError("shapely is required for GeoJSON export") from exc

    if {"x", "y"}.issubset(nodes.columns):
        geoms = [Point(float(x), float(y)) for x, y in zip(nodes["x"], nodes["y"])]
    elif "geometry" in nodes.columns:
        geoms = parse_geometry_series(nodes["geometry"])
    else:
        raise ValueError("nodes need x/y or geometry for GeoJSON export")

    features = []
    for geom, (_, row) in zip(geoms, nodes.iterrows()):
        if geom is None:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(geom),
                "properties": {
                    "node_id": int(row["node_id"]),
                    "scenario_name": str(row["scenario_name"]),
                    "initial_activation_flag": int(row["initial_activation_flag"]),
                    "propagated_impact_score": float(row["propagated_impact_score"]),
                    "impact_class": str(row["impact_class"]),
                    "impacted_flag": int(row["impacted_flag"]),
                },
            }
        )
    write_json({"type": "FeatureCollection", "features": features}, out_path)
    return out_path


def _write_edges_geojson(edges: pd.DataFrame, out_path: Path) -> Path:
    try:
        from shapely.geometry import mapping
    except Exception as exc:
        raise RuntimeError("shapely is required for GeoJSON export") from exc

    if "geometry" not in edges.columns:
        raise ValueError("edges need geometry for GeoJSON export")
    geoms = parse_geometry_series(edges["geometry"])

    features = []
    for geom, (_, row) in zip(geoms, edges.iterrows()):
        if geom is None:
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": mapping(geom),
                "properties": {
                    "edge_id": int(row["edge_id"]),
                    "scenario_name": str(row["scenario_name"]),
                    "edge_impact_score": float(row["edge_impact_score"]),
                    "edge_status": str(row["edge_status"]),
                    "travel_time_multiplier": float(row["travel_time_multiplier"]),
                    "closure_flag": int(row["closure_flag"]),
                },
            }
        )
    write_json({"type": "FeatureCollection", "features": features}, out_path)
    return out_path


def _write_nodes_preview(nodes: pd.DataFrame, out_path: Path, cfg: Model2Config) -> Path:
    sample = nodes if len(nodes) <= cfg.preview_max_records else nodes.sample(cfg.preview_max_records, random_state=cfg.deterministic_seed)
    fig, ax = plt.subplots(figsize=(12, 9))
    if {"x", "y"}.issubset(sample.columns):
        sc = ax.scatter(
            sample["x"].astype(float),
            sample["y"].astype(float),
            c=sample["propagated_impact_score"].astype(float),
            s=5,
            cmap="OrRd",
            alpha=0.8,
        )
        fig.colorbar(sc, ax=ax, label="propagated_impact_score")
        ax.set_xlabel("x")
        ax.set_ylabel("y")
    else:
        ax.hist(sample["propagated_impact_score"].astype(float), bins=30, color="#cc4c02", alpha=0.8)
        ax.set_xlabel("propagated_impact_score")
        ax.set_ylabel("count")
    ax.set_title("Model 2 node scenario impact preview")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def _write_edges_preview(edges: pd.DataFrame, out_path: Path, cfg: Model2Config) -> Path:
    sample = edges if len(edges) <= cfg.preview_max_records else edges.sample(cfg.preview_max_records, random_state=cfg.deterministic_seed)
    fig, ax = plt.subplots(figsize=(12, 9))
    if "geometry" in sample.columns:
        geoms = _safe_parse_geometry_series(sample["geometry"])
        color_map = {"open": "#6baed6", "degraded": "#fd8d3c", "closed": "#e31a1c"}
        if geoms is not None:
            for geom, status in zip(geoms, sample["edge_status"].astype(str)):
                if geom is None:
                    continue
                try:
                    x, y = geom.xy
                except Exception:
                    continue
                ax.plot(x, y, color=color_map.get(status, "#969696"), linewidth=0.8, alpha=0.75)
            ax.set_xlabel("x")
            ax.set_ylabel("y")
        else:
            counts = sample["edge_status"].astype(str).value_counts()
            ax.bar(counts.index.tolist(), counts.values.tolist(), color=["#6baed6", "#fd8d3c", "#e31a1c"][: len(counts)])
            ax.set_ylabel("count")
    else:
        counts = sample["edge_status"].astype(str).value_counts()
        ax.bar(counts.index.tolist(), counts.values.tolist(), color=["#6baed6", "#fd8d3c", "#e31a1c"][: len(counts)])
        ax.set_ylabel("count")
    ax.set_title("Model 2 edge scenario impact preview")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def _write_per_scenario_maps(
    nodes_all: pd.DataFrame,
    edges_all: pd.DataFrame,
    out_dir: Path,
    cfg: Model2Config,
) -> dict[str, str]:
    if "scenario_name" not in nodes_all.columns or "scenario_name" not in edges_all.columns:
        return {}
    paths: dict[str, str] = {}
    scenarios = sorted(set(nodes_all["scenario_name"].astype(str)))
    for scenario_name in scenarios:
        nodes = nodes_all.loc[nodes_all["scenario_name"].astype(str) == scenario_name].copy()
        edges = edges_all.loc[edges_all["scenario_name"].astype(str) == scenario_name].copy()
        if nodes.empty or edges.empty:
            continue
        safe = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in scenario_name)
        out_path = out_dir / f"preview_scenario_{safe}_logic_map.png"
        _write_single_scenario_map(nodes, edges, out_path, cfg)
        paths[f"preview_scenario_{safe}_logic_map"] = str(out_path)
    return paths


def _write_single_scenario_map(nodes: pd.DataFrame, edges: pd.DataFrame, out_path: Path, cfg: Model2Config) -> Path:
    node_sample = nodes if len(nodes) <= cfg.preview_max_records else nodes.sample(cfg.preview_max_records, random_state=cfg.deterministic_seed)
    edge_sample = edges if len(edges) <= cfg.preview_max_records else edges.sample(cfg.preview_max_records, random_state=cfg.deterministic_seed)

    fig, axes = plt.subplots(1, 3, figsize=(20, 7))
    scenario_name = str(node_sample["scenario_name"].iloc[0])
    _draw_edges_base(axes[0], edge_sample, node_sample)
    _draw_nodes_hop_depth(axes[0], node_sample)
    axes[0].set_title(f"{scenario_name}: propagation hop depth")
    axes[0].set_xlabel("x")
    axes[0].set_ylabel("y")

    _draw_edges_base(axes[1], edge_sample, node_sample, alpha=0.25)
    _draw_nodes_impact(axes[1], node_sample)
    axes[1].set_title(f"{scenario_name}: node impact score")
    axes[1].set_xlabel("x")
    axes[1].set_ylabel("y")

    _draw_edges_status(axes[2], edge_sample, node_sample)
    _draw_seed_nodes_overlay(axes[2], node_sample)
    axes[2].set_title(f"{scenario_name}: edge status + initial seeds")
    axes[2].set_xlabel("x")
    axes[2].set_ylabel("y")

    for ax in axes:
        ax.set_aspect("equal", adjustable="box")
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    return out_path


def _node_xy_lookup(nodes: pd.DataFrame) -> dict[int, tuple[float, float]]:
    if not {"node_id", "x", "y"}.issubset(nodes.columns):
        return {}
    return {
        int(row.node_id): (float(row.x), float(row.y))
        for row in nodes[["node_id", "x", "y"]].itertuples(index=False)
    }


def _draw_edges_base(ax: plt.Axes, edges: pd.DataFrame, nodes: pd.DataFrame, alpha: float = 0.2) -> None:
    lookup = _node_xy_lookup(nodes)
    if "geometry" in edges.columns:
        geoms = _safe_parse_geometry_series(edges["geometry"])
        if geoms is not None:
            any_drawn = False
            for geom in geoms:
                if geom is None:
                    continue
                try:
                    x, y = geom.xy
                except Exception:
                    continue
                ax.plot(x, y, color="#999999", linewidth=0.35, alpha=alpha, zorder=1)
                any_drawn = True
            if any_drawn:
                return

    src_col, dst_col = _detect_endpoint_cols(edges)
    for u, v in edges[[src_col, dst_col]].itertuples(index=False):
        uu = int(u)
        vv = int(v)
        if uu not in lookup or vv not in lookup:
            continue
        x0, y0 = lookup[uu]
        x1, y1 = lookup[vv]
        ax.plot([x0, x1], [y0, y1], color="#999999", linewidth=0.35, alpha=alpha, zorder=1)


def _draw_nodes_hop_depth(ax: plt.Axes, nodes: pd.DataFrame) -> None:
    if not {"x", "y"}.issubset(nodes.columns):
        ax.text(0.5, 0.5, "x/y not available", ha="center", va="center")
        return
    hops = nodes["propagation_hop_depth"].astype(float).clip(lower=-1)
    masked = hops.where(hops >= 0, other=float("nan"))
    sc = ax.scatter(
        nodes["x"].astype(float),
        nodes["y"].astype(float),
        c=masked,
        s=7,
        cmap="viridis",
        alpha=0.9,
        zorder=2,
    )
    ax.scatter(
        nodes.loc[nodes["initial_activation_flag"] == 1, "x"].astype(float),
        nodes.loc[nodes["initial_activation_flag"] == 1, "y"].astype(float),
        s=15,
        facecolors="none",
        edgecolors="#000000",
        linewidths=0.45,
        zorder=3,
    )
    plt.colorbar(sc, ax=ax, label="hop depth")


def _draw_nodes_impact(ax: plt.Axes, nodes: pd.DataFrame) -> None:
    if not {"x", "y"}.issubset(nodes.columns):
        ax.text(0.5, 0.5, "x/y not available", ha="center", va="center")
        return
    sc = ax.scatter(
        nodes["x"].astype(float),
        nodes["y"].astype(float),
        c=nodes["propagated_impact_score"].astype(float),
        s=7,
        cmap="OrRd",
        alpha=0.9,
        zorder=2,
    )
    plt.colorbar(sc, ax=ax, label="impact score")


def _draw_edges_status(ax: plt.Axes, edges: pd.DataFrame, nodes: pd.DataFrame) -> None:
    status_colors = {"open": "#6baed6", "degraded": "#fd8d3c", "closed": "#e31a1c"}
    lookup = _node_xy_lookup(nodes)

    if "geometry" in edges.columns:
        geoms = _safe_parse_geometry_series(edges["geometry"])
        if geoms is not None:
            any_drawn = False
            for geom, status in zip(geoms, edges["edge_status"].astype(str)):
                if geom is None:
                    continue
                try:
                    x, y = geom.xy
                except Exception:
                    continue
                ax.plot(x, y, color=status_colors.get(status, "#969696"), linewidth=0.7, alpha=0.85, zorder=1)
                any_drawn = True
            if any_drawn:
                return

    src_col, dst_col = _detect_endpoint_cols(edges)
    for u, v, status in edges[[src_col, dst_col, "edge_status"]].itertuples(index=False):
        uu = int(u)
        vv = int(v)
        if uu not in lookup or vv not in lookup:
            continue
        x0, y0 = lookup[uu]
        x1, y1 = lookup[vv]
        ax.plot([x0, x1], [y0, y1], color=status_colors.get(str(status), "#969696"), linewidth=0.7, alpha=0.85, zorder=1)


def _draw_seed_nodes_overlay(ax: plt.Axes, nodes: pd.DataFrame) -> None:
    if not {"x", "y"}.issubset(nodes.columns):
        return
    seeds = nodes.loc[nodes["initial_activation_flag"] == 1]
    impacted = nodes.loc[nodes["impacted_flag"] == 1]
    if not impacted.empty:
        ax.scatter(
            impacted["x"].astype(float),
            impacted["y"].astype(float),
            s=6,
            color="#1f1f1f",
            alpha=0.35,
            zorder=2,
        )
    if not seeds.empty:
        ax.scatter(
            seeds["x"].astype(float),
            seeds["y"].astype(float),
            s=18,
            marker="x",
            color="#000000",
            alpha=0.95,
            zorder=3,
        )
