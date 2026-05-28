"""Build population-weighted Maastricht origin nodes from CBS 2021 data.

The output is a derived model input for whole-city counterfactual experiments,
not a historical claim that all Maastricht evacuated during July 2021.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import pandas as pd
import requests
import yaml
from shapely.geometry import Point


CBS_GPKG_URL = (
    "https://service.pdok.nl/cbs/wijkenbuurten/2021/atom/downloads/"
    "wijkenbuurten_2021_v3.gpkg"
)
CBS_PAGE_URL = (
    "https://www.cbs.nl/nl-nl/dossier/nederland-regionaal/"
    "geografische-data/wijk-en-buurtkaart-2021"
)
PDOK_ATOM_URL = "https://service.pdok.nl/cbs/wijkenbuurten/2021/atom/index.xml"

DEFAULT_CACHE_PATH = Path("data/cache/cbs_wijkenbuurten_2021/wijkenbuurten_2021_v3.gpkg")
DEFAULT_OUTPUT_DIR = Path("data/models/model3_population_demand")
DEFAULT_SCENARIO = Path("scenarios/maastricht_city_boundary_smoke.yaml")
DEFAULT_POPULATION_SCENARIO = Path("scenarios/maastricht_city_population_weighted.yaml")
DEFAULT_GRAPH_CRS = "EPSG:32631"
DEFAULT_NUM_AGENTS = 3000

WEIGHT_CANDIDATES = [
    ("personenautos_totaal", "passenger cars"),
    ("aantal_huishoudens", "households"),
    ("aantal_inwoners", "population"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cbs-gpkg", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--base-scenario", type=Path, default=DEFAULT_SCENARIO)
    parser.add_argument("--scenario-out", type=Path, default=DEFAULT_POPULATION_SCENARIO)
    parser.add_argument("--graph-crs", default=DEFAULT_GRAPH_CRS)
    parser.add_argument("--num-agents", type=int, default=DEFAULT_NUM_AGENTS)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()

    if not args.cbs_gpkg.exists():
        if args.no_download:
            raise FileNotFoundError(f"CBS GeoPackage not found: {args.cbs_gpkg}")
        _download(args.cbs_gpkg)

    base = _read_yaml(args.base_scenario)
    exit_ids = [int(node_id) for node_id in base["network"]["exit_node_ids"]]
    nodes_path = Path(base["network"]["nodes_path"])
    edges_path = Path(base["network"]["edges_path"])

    zones = _load_maastricht_zones(args.cbs_gpkg, args.graph_crs)
    zone_rows = _zone_rows(zones)
    nodes = _load_nodes(nodes_path, args.graph_crs)
    mapped = _map_zones_to_nodes(zone_rows, nodes, exit_ids)
    origin_nodes = _aggregate_origin_nodes(mapped)
    nearest_exit = _nearest_exit_distribution(origin_nodes, edges_path, nodes_path, exit_ids)
    equal_weight = _equal_weight_comparison(base, edges_path, nodes_path, exit_ids)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "maastricht_population_origins_2021.csv"
    yaml_path = args.output_dir / "maastricht_population_origins_2021.yaml"
    parquet_path = args.output_dir / "maastricht_population_origin_nodes.parquet"
    audit_json_path = args.output_dir / "population_demand_audit.json"
    audit_md_path = args.output_dir / "population_demand_audit.md"
    readme_path = args.output_dir / "README.md"

    mapped.to_csv(csv_path, index=False)
    origin_nodes.to_parquet(parquet_path, index=False)

    payload = _origin_yaml(origin_nodes, mapped, args.num_agents)
    _write_yaml(payload, yaml_path)
    _write_population_scenario(base, origin_nodes, args.scenario_out, args.num_agents)

    audit = _audit_payload(
        mapped=mapped,
        origin_nodes=origin_nodes,
        nearest_exit=nearest_exit,
        equal_weight=equal_weight,
        output_files={
            "csv": csv_path,
            "yaml": yaml_path,
            "parquet": parquet_path,
            "scenario": args.scenario_out,
        },
    )
    audit_json_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    audit_md_path.write_text(_audit_markdown(audit), encoding="utf-8")
    readme_path.write_text(_readme_markdown(audit), encoding="utf-8")

    print(f"[OK] wrote {csv_path}")
    print(f"[OK] wrote {yaml_path}")
    print(f"[OK] wrote {parquet_path}")
    print(f"[OK] wrote {audit_json_path}")
    print(f"[OK] wrote {audit_md_path}")
    print(f"[OK] wrote {readme_path}")
    print(f"[OK] wrote {args.scenario_out}")


def _download(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(CBS_GPKG_URL, stream=True, timeout=60) as response:
        response.raise_for_status()
        with path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)


def _read_yaml(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected mapping in {path}")
    return payload


def _write_yaml(payload: dict[str, Any], path: Path) -> None:
    path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=False),
        encoding="utf-8",
    )


def _load_maastricht_zones(path: Path, target_crs: str) -> gpd.GeoDataFrame:
    zones = gpd.read_file(path, layer="buurten")
    zones = zones[zones["gemeentenaam"].astype(str).eq("Maastricht")].copy()
    zones = zones[zones["water"].astype(str).str.upper().ne("JA")].copy()
    if zones.empty:
        raise ValueError("No Maastricht non-water buurten found in CBS source")
    return zones.to_crs(target_crs)


def _zone_rows(zones: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    rows = zones.copy()
    weights = []
    weight_sources = []
    for row in rows.itertuples(index=False):
        weight, source = _select_weight(row._asdict())
        weights.append(weight)
        weight_sources.append(source)
    rows["demand_weight"] = weights
    rows["demand_weight_source"] = weight_sources
    rows = rows[rows["demand_weight"] > 0].copy()
    if rows.empty:
        raise ValueError("No Maastricht zones have positive demand weight")
    return rows


def _select_weight(row: dict[str, Any]) -> tuple[float, str]:
    for column, label in WEIGHT_CANDIDATES:
        value = row.get(column)
        if value is None:
            continue
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(numeric) and numeric > 0:
            return numeric, column
    return 0.0, "none"


def _load_nodes(path: Path, graph_crs: str) -> gpd.GeoDataFrame:
    nodes = pd.read_parquet(path)
    if "node_id" not in nodes.columns or "x" not in nodes.columns or "y" not in nodes.columns:
        raise ValueError(f"Node parquet missing node_id/x/y columns: {path}")
    return gpd.GeoDataFrame(
        nodes.copy(),
        geometry=[Point(xy) for xy in zip(nodes["x"], nodes["y"], strict=True)],
        crs=graph_crs,
    )


def _map_zones_to_nodes(
    zones: gpd.GeoDataFrame,
    nodes: gpd.GeoDataFrame,
    exit_ids: list[int],
) -> pd.DataFrame:
    municipality = zones.geometry.union_all()
    candidates = nodes[
        ~nodes["node_id"].astype(int).isin(exit_ids)
        & nodes.geometry.apply(municipality.covers)
    ].copy()
    if candidates.empty:
        raise ValueError("No road-network candidate nodes inside Maastricht municipality")

    rows = []
    for zone in zones.itertuples(index=False):
        zone_dict = zone._asdict()
        geometry = zone_dict["geometry"]
        representative = geometry.representative_point()
        inside = candidates[candidates.geometry.apply(geometry.covers)].copy()
        if inside.empty:
            pool = candidates.copy()
            mapping_method = "nearest_maastricht_node_no_node_inside_zone"
        else:
            pool = inside
            mapping_method = "nearest_preferred_node_inside_zone"

        selected = _select_node(pool, representative)
        distance_m = float(selected.geometry.distance(representative))
        rows.append({
            "zone_code": str(zone_dict["buurtcode"]),
            "zone_name": str(zone_dict["buurtnaam"]),
            "wijkcode": str(zone_dict["wijkcode"]),
            "gemeentecode": str(zone_dict["gemeentecode"]),
            "gemeentenaam": str(zone_dict["gemeentenaam"]),
            "weight": float(zone_dict["demand_weight"]),
            "weight_source": str(zone_dict["demand_weight_source"]),
            "population": _number_or_none(zone_dict.get("aantal_inwoners")),
            "households": _number_or_none(zone_dict.get("aantal_huishoudens")),
            "passenger_cars": _number_or_none(zone_dict.get("personenautos_totaal")),
            "selected_node_id": int(selected.node_id),
            "node_x": float(selected.x),
            "node_y": float(selected.y),
            "node_class": str(getattr(selected, "node_class", "")),
            "is_intersection": bool(getattr(selected, "is_intersection", False)),
            "is_major_intersection": bool(getattr(selected, "is_major_intersection", False)),
            "total_degree": int(getattr(selected, "total_degree", 0)),
            "mapping_method": mapping_method,
            "distance_to_zone_representative_m": round(distance_m, 3),
        })
    return pd.DataFrame(rows).sort_values(["weight", "zone_code"], ascending=[False, True])


def _select_node(pool: gpd.GeoDataFrame, representative: Point) -> Any:
    ranked = pool.copy()
    ranked["distance_to_representative_m"] = ranked.geometry.distance(representative)
    ranked["major_rank"] = ranked.get("is_major_intersection", False).astype(int)
    ranked["intersection_rank"] = ranked.get("is_intersection", False).astype(int)
    ranked["degree_rank"] = ranked.get("total_degree", 0).astype(int)
    ranked = ranked.sort_values(
        ["major_rank", "intersection_rank", "degree_rank", "distance_to_representative_m"],
        ascending=[False, False, False, True],
    )
    return ranked.iloc[0]


def _aggregate_origin_nodes(mapped: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for node_id, group in mapped.groupby("selected_node_id", sort=False):
        first = group.iloc[0]
        rows.append({
            "node_id": int(node_id),
            "weight": float(group["weight"].sum()),
            "zone_count": int(len(group)),
            "zone_codes": ";".join(group["zone_code"].astype(str)),
            "zone_names": ";".join(group["zone_name"].astype(str)),
            "weight_source": ";".join(sorted(set(group["weight_source"].astype(str)))),
            "x": float(first["node_x"]),
            "y": float(first["node_y"]),
            "node_class": first["node_class"],
            "is_intersection": bool(first["is_intersection"]),
            "is_major_intersection": bool(first["is_major_intersection"]),
            "total_degree": int(first["total_degree"]),
        })
    return pd.DataFrame(rows).sort_values(["weight", "node_id"], ascending=[False, True])


def _build_shortest_path_graph(nodes_path: Path, edges_path: Path) -> nx.DiGraph:
    nodes = pd.read_parquet(nodes_path, columns=["node_id"])
    edges = pd.read_parquet(edges_path, columns=["u", "v", "length", "ff_time_sec"])
    graph = nx.DiGraph()
    graph.add_nodes_from(int(node_id) for node_id in nodes["node_id"])
    for edge in edges.itertuples(index=False):
        u = int(edge.u)
        v = int(edge.v)
        length = float(edge.length)
        ff_time = float(edge.ff_time_sec)
        existing = graph.get_edge_data(u, v)
        if existing is None or length < existing["length_m"]:
            graph.add_edge(u, v, length_m=length, ff_time_sec=ff_time)
    return graph


def _nearest_exit_distribution(
    origin_nodes: pd.DataFrame,
    edges_path: Path,
    nodes_path: Path,
    exit_ids: list[int],
) -> dict[str, Any]:
    graph = _build_shortest_path_graph(nodes_path, edges_path)
    rows = []
    counts = {str(exit_id): 0 for exit_id in exit_ids}
    weights = {str(exit_id): 0.0 for exit_id in exit_ids}
    unreachable = []
    for row in origin_nodes.itertuples(index=False):
        origin = int(row.node_id)
        try:
            lengths = nx.single_source_dijkstra_path_length(graph, origin, weight="length_m")
        except nx.NodeNotFound:
            unreachable.append(origin)
            continue
        reachable = [(exit_id, lengths.get(exit_id)) for exit_id in exit_ids if lengths.get(exit_id) is not None]
        if not reachable:
            unreachable.append(origin)
            continue
        exit_id, distance = min(reachable, key=lambda item: item[1])
        counts[str(exit_id)] += 1
        weights[str(exit_id)] += float(row.weight)
        rows.append({
            "origin_node": origin,
            "weight": float(row.weight),
            "closest_exit": int(exit_id),
            "distance_m": round(float(distance), 3),
        })

    total_weight = sum(weights.values())
    dominant_weight = max(weights.values()) if weights else 0.0
    return {
        "counts": counts,
        "weights": {key: round(value, 3) for key, value in weights.items()},
        "dominant_weighted_exit_share": dominant_weight / total_weight if total_weight else None,
        "unreachable_origin_nodes": unreachable,
        "origin_exit_rows": rows,
    }


def _equal_weight_comparison(
    base: dict[str, Any],
    edges_path: Path,
    nodes_path: Path,
    exit_ids: list[int],
) -> dict[str, Any]:
    origins = []
    generated = base.get("demand", {}).get("generated", [])
    if isinstance(generated, dict):
        generated = [generated]
    for group in generated:
        if group.get("mode") == "weighted_nodes":
            origins.extend(int(item["node_id"]) for item in group.get("origins", []))
    origin_nodes = pd.DataFrame({"node_id": sorted(set(origins)), "weight": 1.0})
    nearest = _nearest_exit_distribution(origin_nodes, edges_path, nodes_path, exit_ids)
    return {
        "scenario": str(DEFAULT_SCENARIO),
        "origin_count": int(len(origin_nodes)),
        "total_weight": float(origin_nodes["weight"].sum()) if not origin_nodes.empty else 0.0,
        "nearest_exit_counts": nearest["counts"],
        "nearest_exit_weights": nearest["weights"],
        "dominant_weighted_exit_share": nearest["dominant_weighted_exit_share"],
        "unreachable_origin_nodes": nearest["unreachable_origin_nodes"],
    }


def _origin_yaml(
    origin_nodes: pd.DataFrame,
    mapped: pd.DataFrame,
    num_agents: int,
) -> dict[str, Any]:
    origins = [
        {"node_id": int(row.node_id), "weight": round(float(row.weight), 6)}
        for row in origin_nodes.itertuples(index=False)
    ]
    return {
        "version": 1,
        "model": "model3_population_demand",
        "scope": "Maastricht municipality whole-city counterfactual demand",
        "year": 2021,
        "source": {
            "name": "CBS Wijk- en Buurtkaart 2021 versie 3",
            "cbs_page": CBS_PAGE_URL,
            "pdok_atom": PDOK_ATOM_URL,
            "cached_geopackage": str(DEFAULT_CACHE_PATH),
        },
        "weight_priority": [column for column, _ in WEIGHT_CANDIDATES],
        "selected_weight_variable": _dominant_weight_source(mapped),
        "total_weight": round(float(mapped["weight"].sum()), 6),
        "zones_used": int(len(mapped)),
        "origin_nodes": origins,
        "scenario_fragment": {
            "demand": {
                "generated": {
                    "mode": "weighted_nodes",
                    "name": "maastricht_city_population_weighted_2021",
                    "num_agents": int(num_agents),
                    "num_vehicles_per_agent": 1,
                    "departure_tick": 0,
                    "origins": origins,
                }
            }
        },
    }


def _write_population_scenario(
    base: dict[str, Any],
    origin_nodes: pd.DataFrame,
    scenario_out: Path,
    num_agents: int,
) -> None:
    scenario = dict(base)
    scenario["demand"] = {
        "generated": {
            "mode": "weighted_nodes",
            "name": "maastricht_city_population_weighted_2021",
            "num_agents": int(num_agents),
            "num_vehicles_per_agent": 1,
            "departure_tick": 0,
            "origins": [
                {"node_id": int(row.node_id), "weight": round(float(row.weight), 6)}
                for row in origin_nodes.itertuples(index=False)
            ],
        }
    }
    scenario_out.parent.mkdir(parents=True, exist_ok=True)
    _write_yaml(scenario, scenario_out)


def _audit_payload(
    *,
    mapped: pd.DataFrame,
    origin_nodes: pd.DataFrame,
    nearest_exit: dict[str, Any],
    equal_weight: dict[str, Any],
    output_files: dict[str, Path],
) -> dict[str, Any]:
    no_belgian = mapped["gemeentenaam"].astype(str).eq("Maastricht").all()
    failed = mapped[mapped["mapping_method"].ne("nearest_preferred_node_inside_zone")]
    fallback_weight = float(failed["weight"].sum()) if not failed.empty else 0.0
    total_weight = float(mapped["weight"].sum())
    top_zones = mapped.sort_values("weight", ascending=False).head(10)
    top_origins = origin_nodes.sort_values("weight", ascending=False).head(10)
    return {
        "model": "model3_population_demand",
        "year": 2021,
        "source": {
            "name": "CBS Wijk- en Buurtkaart 2021 versie 3 via PDOK Atom GeoPackage",
            "cbs_page": CBS_PAGE_URL,
            "pdok_atom": PDOK_ATOM_URL,
            "weight_priority": [column for column, _ in WEIGHT_CANDIDATES],
        },
        "weight_variable": _dominant_weight_source(mapped),
        "total_weight": round(total_weight, 3),
        "zones_used": int(len(mapped)),
        "origin_nodes": int(len(origin_nodes)),
        "zones_failed_to_map_inside_own_polygon": int(len(failed)),
        "failed_zone_codes": failed["zone_code"].astype(str).tolist(),
        "fallback_mapped_weight": round(fallback_weight, 3),
        "fallback_mapped_weight_share": fallback_weight / total_weight if total_weight else 0.0,
        "no_belgian_origins": bool(no_belgian),
        "nearest_exit_distribution": {
            "origin_counts": nearest_exit["counts"],
            "weighted_counts": nearest_exit["weights"],
            "dominant_weighted_exit_share": nearest_exit["dominant_weighted_exit_share"],
            "unreachable_origin_nodes": nearest_exit["unreachable_origin_nodes"],
        },
        "equal_weight_city_comparison": equal_weight,
        "top_weighted_zones": [
            {
                "zone_code": row.zone_code,
                "zone_name": row.zone_name,
                "weight": round(float(row.weight), 3),
                "selected_node_id": int(row.selected_node_id),
            }
            for row in top_zones.itertuples(index=False)
        ],
        "top_weighted_origins": [
            {
                "node_id": int(row.node_id),
                "weight": round(float(row.weight), 3),
                "zone_count": int(row.zone_count),
                "zone_names": row.zone_names,
            }
            for row in top_origins.itertuples(index=False)
        ],
        "output_files": {key: str(path) for key, path in output_files.items()},
    }


def _audit_markdown(audit: dict[str, Any]) -> str:
    top_zones = "\n".join(
        f"| {item['zone_code']} | {item['zone_name']} | {item['weight']:.0f} | {item['selected_node_id']} |"
        for item in audit["top_weighted_zones"]
    )
    top_origins = "\n".join(
        f"| {item['node_id']} | {item['weight']:.0f} | {item['zone_count']} | {item['zone_names']} |"
        for item in audit["top_weighted_origins"]
    )
    nearest = audit["nearest_exit_distribution"]
    equal = audit["equal_weight_city_comparison"]
    return f"""# Population Demand Audit

Model: `model3_population_demand`

Source: CBS Wijk- en Buurtkaart 2021 versie 3 via PDOK Atom GeoPackage.

## Summary

- Total demand weight: `{audit['total_weight']:.0f}`
- Weight variable: `{audit['weight_variable']}`
- CBS zones used: `{audit['zones_used']}`
- Origin nodes: `{audit['origin_nodes']}`
- Zones not mapped to a node inside their own polygon: `{audit['zones_failed_to_map_inside_own_polygon']}`
- Fallback-mapped weight share: `{audit['fallback_mapped_weight_share']:.3f}`
- Belgian residential origins: `{'no' if audit['no_belgian_origins'] else 'yes'}`

## Top Weighted Zones

| Zone code | Zone name | Weight | Selected node |
|---|---|---:|---:|
{top_zones}

## Top Weighted Origin Nodes

| Node | Weight | Zone count | Zones |
|---:|---:|---:|---|
{top_origins}

## Nearest Exit Distribution

Population-weighted closest-exit weights:

```json
{json.dumps(nearest['weighted_counts'], indent=2)}
```

Dominant weighted exit share: `{nearest['dominant_weighted_exit_share']:.3f}`

Unreachable origin nodes: `{len(nearest['unreachable_origin_nodes'])}`

## Equal-Weight City Comparison

- Equal-weight origin nodes: `{equal['origin_count']}`
- Equal-weight total weight: `{equal['total_weight']:.0f}`
- Equal-weight dominant exit share: `{equal['dominant_weighted_exit_share']:.3f}`
- Population-weighted origin nodes: `{audit['origin_nodes']}`
- Population-weighted total weight: `{audit['total_weight']:.0f}`
- Population-weighted dominant exit share: `{nearest['dominant_weighted_exit_share']:.3f}`

Interpretation: the old city scenario is a spatial smoke test. This model is the
preferred whole-city counterfactual demand input because it weights Maastricht
origins by official 2021 passenger-car counts where available.
"""


def _readme_markdown(audit: dict[str, Any]) -> str:
    return f"""# Model 3 Population Demand

This directory contains the derived population-weighted Maastricht demand model
for whole-city counterfactual evacuation experiments.

It is not a historical claim that all Maastricht evacuated in July 2021. The
Randwyck/Heugem case remains the historical validation anchor.

## Source

- CBS Wijk- en Buurtkaart 2021 versie 3: {CBS_PAGE_URL}
- PDOK Atom feed: {PDOK_ATOM_URL}
- Cached source GeoPackage: `data/cache/cbs_wijkenbuurten_2021/wijkenbuurten_2021_v3.gpkg`

The source contains official CBS 2021 buurt geometries and key figures. The
builder uses `personenautos_totaal` as the preferred demand weight, then falls
back to households and population only if passenger cars are unavailable.

## Outputs

- `maastricht_population_origins_2021.csv`: one row per CBS buurt mapped to a road node.
- `maastricht_population_origins_2021.yaml`: scenario-ready weighted origin list.
- `maastricht_population_origin_nodes.parquet`: aggregated origin-node model input.
- `population_demand_audit.json`: machine-readable audit.
- `population_demand_audit.md`: human-readable audit.

## Current Model

- Weight variable: `{audit['weight_variable']}`
- Total weight: `{audit['total_weight']:.0f}`
- Zones used: `{audit['zones_used']}`
- Origin nodes: `{audit['origin_nodes']}`
- Belgian residential origins: `{'no' if audit['no_belgian_origins'] else 'yes'}`

## Rebuild

```powershell
.\\.venv\\Scripts\\python.exe .\\scripts\\build_population_demand.py --no-download
```
"""


def _number_or_none(value: Any) -> float | None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(numeric):
        return None
    return numeric


def _dominant_weight_source(mapped: pd.DataFrame) -> str:
    counts = mapped["weight_source"].value_counts()
    return str(counts.index[0]) if len(counts) else "unknown"


if __name__ == "__main__":
    main()
