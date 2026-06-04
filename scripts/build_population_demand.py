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
DEFAULT_SCENARIO = Path("scenarios/maastricht_city_population_weighted.yaml")
DEFAULT_POPULATION_SCENARIO = Path("scenarios/maastricht_city_population_weighted.yaml")
DEFAULT_GRAPH_CRS = "EPSG:32631"
DEFAULT_NUM_AGENTS = 3000
DEFAULT_NODES_PER_ZONE = 8
DEFAULT_ZONE_SPREAD_FACTOR = 0.5
DEFAULT_MIN_ZONE_SPREAD_M = 150.0
DEFAULT_MAX_ZONE_SPREAD_M = 1000.0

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
    parser.add_argument("--nodes-per-zone", type=int, default=DEFAULT_NODES_PER_ZONE)
    parser.add_argument("--zone-spread-factor", type=float, default=DEFAULT_ZONE_SPREAD_FACTOR)
    parser.add_argument("--min-zone-spread-m", type=float, default=DEFAULT_MIN_ZONE_SPREAD_M)
    parser.add_argument("--max-zone-spread-m", type=float, default=DEFAULT_MAX_ZONE_SPREAD_M)
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args()

    _validate_spatial_args(args)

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
    reachable_node_ids = _nodes_reaching_exits(edges_path, nodes_path, exit_ids)
    allocation_config = {
        "nodes_per_zone": int(args.nodes_per_zone),
        "zone_spread_factor": float(args.zone_spread_factor),
        "min_zone_spread_m": float(args.min_zone_spread_m),
        "max_zone_spread_m": float(args.max_zone_spread_m),
    }
    mapped = _map_zones_to_nodes(
        zone_rows,
        nodes,
        exit_ids,
        reachable_node_ids,
        **allocation_config,
    )
    origin_nodes = _aggregate_origin_nodes(mapped)
    nearest_exit = _nearest_exit_distribution(origin_nodes, edges_path, nodes_path, exit_ids)
    equal_weight = _equal_weight_comparison(origin_nodes, edges_path, nodes_path, exit_ids)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "maastricht_population_origins_2021.csv"
    yaml_path = args.output_dir / "maastricht_population_origins_2021.yaml"
    parquet_path = args.output_dir / "maastricht_population_origin_nodes.parquet"
    origin_buurt_path = args.output_dir / "origin_node_to_buurt.parquet"
    audit_json_path = args.output_dir / "population_demand_audit.json"
    audit_md_path = args.output_dir / "population_demand_audit.md"
    readme_path = args.output_dir / "README.md"

    mapped.to_csv(csv_path, index=False)
    origin_nodes.to_parquet(parquet_path, index=False)
    _origin_node_to_buurt(mapped).to_parquet(origin_buurt_path, index=False)

    payload = _origin_yaml(origin_nodes, mapped, args.num_agents, allocation_config)
    _write_yaml(payload, yaml_path)
    _write_population_scenario(base, origin_nodes, args.scenario_out, args.num_agents)

    audit = _audit_payload(
        mapped=mapped,
        origin_nodes=origin_nodes,
        nearest_exit=nearest_exit,
        equal_weight=equal_weight,
        allocation_config=allocation_config,
        output_files={
            "csv": csv_path,
            "yaml": yaml_path,
            "parquet": parquet_path,
            "origin_node_to_buurt": origin_buurt_path,
            "scenario": args.scenario_out,
        },
    )
    audit_json_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    audit_md_path.write_text(_audit_markdown(audit), encoding="utf-8")
    readme_path.write_text(_readme_markdown(audit), encoding="utf-8")

    print(f"[OK] wrote {csv_path}")
    print(f"[OK] wrote {yaml_path}")
    print(f"[OK] wrote {parquet_path}")
    print(f"[OK] wrote {origin_buurt_path}")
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


def _validate_spatial_args(args: argparse.Namespace) -> None:
    if args.nodes_per_zone < 1:
        raise ValueError("--nodes-per-zone must be at least 1")
    if args.zone_spread_factor <= 0:
        raise ValueError("--zone-spread-factor must be positive")
    if args.min_zone_spread_m <= 0:
        raise ValueError("--min-zone-spread-m must be positive")
    if args.max_zone_spread_m < args.min_zone_spread_m:
        raise ValueError("--max-zone-spread-m must be greater than or equal to --min-zone-spread-m")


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
    rows["zone_area_m2"] = rows.geometry.area.astype(float)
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
    reachable_node_ids: set[int],
    nodes_per_zone: int,
    zone_spread_factor: float,
    min_zone_spread_m: float,
    max_zone_spread_m: float,
) -> pd.DataFrame:
    municipality = zones.geometry.union_all()
    candidates = nodes[
        ~nodes["node_id"].astype(int).isin(exit_ids)
        & nodes["node_id"].astype(int).isin(reachable_node_ids)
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
            allocation_method = "uniform_fallback"
        else:
            pool = inside
            mapping_method = "gaussian_nodes_inside_zone"
            allocation_method = "gaussian_distance"

        zone_weight = float(zone_dict["demand_weight"])
        zone_area_m2 = float(zone_dict.get("zone_area_m2", geometry.area))
        sigma_m = _zone_spread_sigma(
            zone_area_m2,
            spread_factor=zone_spread_factor,
            min_spread_m=min_zone_spread_m,
            max_spread_m=max_zone_spread_m,
        )
        selected = _select_nodes(
            pool,
            representative,
            nodes_per_zone,
            sigma_m,
            uniform_allocation=inside.empty,
        )
        for rank, node in enumerate(selected.itertuples(index=False), start=1):
            distance_m = float(getattr(node, "distance_to_representative_m"))
            allocation_share = float(getattr(node, "allocation_share"))
            rows.append({
                "zone_code": str(zone_dict["buurtcode"]),
                "zone_name": str(zone_dict["buurtnaam"]),
                "wijkcode": str(zone_dict["wijkcode"]),
                "gemeentecode": str(zone_dict["gemeentecode"]),
                "gemeentenaam": str(zone_dict["gemeentenaam"]),
                "weight": zone_weight * allocation_share,
                "zone_weight": zone_weight,
                "allocation_share": allocation_share,
                "weight_source": str(zone_dict["demand_weight_source"]),
                "population": _number_or_none(zone_dict.get("aantal_inwoners")),
                "households": _number_or_none(zone_dict.get("aantal_huishoudens")),
                "passenger_cars": _number_or_none(zone_dict.get("personenautos_totaal")),
                "zone_area_m2": round(zone_area_m2, 3),
                "population_density_per_km2": _density_per_km2(
                    zone_dict.get("aantal_inwoners"),
                    zone_area_m2,
                ),
                "passenger_car_density_per_km2": _density_per_km2(
                    zone_dict.get("personenautos_totaal"),
                    zone_area_m2,
                ),
                "selected_node_id": int(node.node_id),
                "node_x": float(node.x),
                "node_y": float(node.y),
                "node_class": str(getattr(node, "node_class", "")),
                "is_intersection": bool(getattr(node, "is_intersection", False)),
                "is_major_intersection": bool(getattr(node, "is_major_intersection", False)),
                "total_degree": int(getattr(node, "total_degree", 0)),
                "mapping_method": mapping_method,
                "allocation_method": allocation_method,
                "zone_candidate_nodes": int(len(inside)),
                "zone_selected_nodes": int(len(selected)),
                "zone_node_rank": rank,
                "zone_spread_sigma_m": round(sigma_m, 3),
                "distance_to_zone_representative_m": round(distance_m, 3),
            })
    return pd.DataFrame(rows).sort_values(["weight", "zone_code"], ascending=[False, True])


def _zone_spread_sigma(
    area_m2: float,
    *,
    spread_factor: float,
    min_spread_m: float,
    max_spread_m: float,
) -> float:
    equivalent_radius = math.sqrt(max(area_m2, 1.0) / math.pi)
    return min(max(equivalent_radius * spread_factor, min_spread_m), max_spread_m)


def _select_nodes(
    pool: gpd.GeoDataFrame,
    representative: Point,
    nodes_per_zone: int,
    sigma_m: float,
    uniform_allocation: bool = False,
) -> gpd.GeoDataFrame:
    if "node_class" in pool.columns:
        non_connector = pool[pool["node_class"].astype(str).ne("connector")]
    else:
        non_connector = pool.iloc[0:0]
    ranked = non_connector.copy() if not non_connector.empty else pool.copy()
    ranked["distance_to_representative_m"] = ranked.geometry.distance(representative)
    ranked["degree_rank"] = ranked.get("total_degree", 0).astype(int)
    ranked = ranked.sort_values(
        ["distance_to_representative_m", "degree_rank", "node_id"],
        ascending=[True, False, True],
    ).head(nodes_per_zone).copy()
    if uniform_allocation:
        ranked["allocation_share"] = 1.0 / len(ranked)
        return ranked

    raw_weights = [
        math.exp(-0.5 * (float(distance) / sigma_m) ** 2)
        for distance in ranked["distance_to_representative_m"]
    ]
    total = sum(raw_weights)
    if total <= 0:
        ranked["allocation_share"] = 1.0 / len(ranked)
    else:
        ranked["allocation_share"] = [value / total for value in raw_weights]
    return ranked


def _aggregate_origin_nodes(mapped: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for node_id, group in mapped.groupby("selected_node_id", sort=False):
        first = group.iloc[0]
        zones = group.drop_duplicates("zone_code")
        rows.append({
            "node_id": int(node_id),
            "weight": float(group["weight"].sum()),
            "zone_count": int(len(zones)),
            "allocation_count": int(len(group)),
            "zone_codes": ";".join(zones["zone_code"].astype(str)),
            "zone_names": ";".join(zones["zone_name"].astype(str)),
            "weight_source": ";".join(sorted(set(group["weight_source"].astype(str)))),
            "x": float(first["node_x"]),
            "y": float(first["node_y"]),
            "node_class": first["node_class"],
            "is_intersection": bool(first["is_intersection"]),
            "is_major_intersection": bool(first["is_major_intersection"]),
            "total_degree": int(first["total_degree"]),
        })
    return pd.DataFrame(rows).sort_values(["weight", "node_id"], ascending=[False, True])


def _origin_node_to_buurt(mapped: pd.DataFrame) -> pd.DataFrame:
    """One row per generated origin node and contributing CBS buurt.

    A road node can represent demand from several buurten after aggregation.
    `origin_buurt_share` is the share of that node's demand weight belonging
    to the buurt, so downstream agent outcomes can be assigned proportionally.
    """
    rows = []
    group_cols = ["selected_node_id", "zone_code", "zone_name"]
    for (node_id, zone_code, zone_name), group in mapped.groupby(group_cols, sort=False):
        first = group.iloc[0]
        rows.append({
            "origin_node": int(node_id),
            "buurt_code": str(zone_code),
            "buurt_name": str(zone_name),
            "allocation_weight": float(group["weight"].sum()),
            "zone_weight": float(first["zone_weight"]),
            "weight_source": str(first["weight_source"]),
            "wijkcode": str(first["wijkcode"]),
            "gemeentecode": str(first["gemeentecode"]),
            "gemeentenaam": str(first["gemeentenaam"]),
            "mapping_method": ";".join(sorted(set(group["mapping_method"].astype(str)))),
            "allocation_method": ";".join(sorted(set(group["allocation_method"].astype(str)))),
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    totals = out.groupby("origin_node")["allocation_weight"].transform("sum")
    out["origin_total_weight"] = totals
    out["origin_buurt_share"] = out["allocation_weight"] / totals
    return out.sort_values(
        ["allocation_weight", "origin_node", "buurt_code"],
        ascending=[False, True, True],
    )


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


def _nodes_reaching_exits(edges_path: Path, nodes_path: Path, exit_ids: list[int]) -> set[int]:
    graph = _build_shortest_path_graph(nodes_path, edges_path)
    reverse_graph = graph.reverse(copy=False)
    reachable: set[int] = set()
    for exit_id in exit_ids:
        if exit_id not in reverse_graph:
            continue
        reachable.update(
            int(node_id)
            for node_id in nx.single_source_dijkstra_path_length(
                reverse_graph,
                exit_id,
                weight="length_m",
            )
        )
    return reachable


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
    generated_origin_nodes: pd.DataFrame,
    edges_path: Path,
    nodes_path: Path,
    exit_ids: list[int],
) -> dict[str, Any]:
    origins = sorted(set(int(node_id) for node_id in generated_origin_nodes["node_id"]))
    origin_nodes = pd.DataFrame({"node_id": origins, "weight": 1.0})
    nearest = _nearest_exit_distribution(origin_nodes, edges_path, nodes_path, exit_ids)
    return {
        "scenario": "equal-weight version of generated population origin nodes",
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
    allocation_config: dict[str, float | int],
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
        "spatial_allocation": allocation_config,
        "total_weight": round(float(mapped["weight"].sum()), 6),
        "zones_used": int(mapped["zone_code"].nunique()),
        "allocation_rows": int(len(mapped)),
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
    allocation_config: dict[str, float | int],
    output_files: dict[str, Path],
) -> dict[str, Any]:
    no_belgian = mapped["gemeentenaam"].astype(str).eq("Maastricht").all()
    failed = mapped[mapped["mapping_method"].ne("gaussian_nodes_inside_zone")]
    failed_zones = failed.drop_duplicates("zone_code")
    fallback_weight = float(failed["weight"].sum()) if not failed.empty else 0.0
    zone_totals = mapped.drop_duplicates("zone_code")
    total_weight = float(mapped["weight"].sum())
    top_zones = _zone_summary(mapped).sort_values("weight", ascending=False).head(10)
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
        "spatial_allocation": allocation_config,
        "total_weight": round(total_weight, 3),
        "zones_used": int(zone_totals["zone_code"].nunique()),
        "allocation_rows": int(len(mapped)),
        "origin_nodes": int(len(origin_nodes)),
        "zones_failed_to_map_inside_own_polygon": int(len(failed_zones)),
        "failed_zone_codes": failed_zones["zone_code"].astype(str).tolist(),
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
                "selected_nodes": row.selected_nodes,
                "selected_node_count": int(row.selected_node_count),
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
        f"| {item['zone_code']} | {item['zone_name']} | {item['weight']:.0f} | {item['selected_node_count']} | {item['selected_nodes']} |"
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
- Max nodes per zone: `{audit['spatial_allocation']['nodes_per_zone']}`
- CBS zones used: `{audit['zones_used']}`
- CBS-to-node allocation rows: `{audit['allocation_rows']}`
- Origin nodes: `{audit['origin_nodes']}`
- Zones not mapped to a node inside their own polygon: `{audit['zones_failed_to_map_inside_own_polygon']}`
- Fallback-mapped weight share: `{audit['fallback_mapped_weight_share']:.3f}`
- Belgian residential origins: `{'no' if audit['no_belgian_origins'] else 'yes'}`

## Top Weighted Zones

| Zone code | Zone name | Weight | Node count | Selected nodes |
|---|---|---:|---:|---|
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

- Equal-weight generated origin nodes: `{equal['origin_count']}`
- Equal-weight total weight: `{equal['total_weight']:.0f}`
- Equal-weight dominant exit share: `{equal['dominant_weighted_exit_share']:.3f}`
- Population-weighted origin nodes: `{audit['origin_nodes']}`
- Population-weighted total weight: `{audit['total_weight']:.0f}`
- Population-weighted dominant exit share: `{nearest['dominant_weighted_exit_share']:.3f}`

Interpretation: this model keeps the official Maastricht passenger-car weights
but spreads each buurt across multiple road-network origin nodes instead of
collapsing every buurt to one node. Fallback zones without internal graph nodes
are split uniformly across their nearest reachable candidates.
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
back to households and population only if passenger cars are unavailable. Each
buurt is allocated over multiple nearby road nodes with a Gaussian distance
weight inside the buurt polygon where possible. Fallback zones without internal
graph nodes are split uniformly across their nearest reachable candidates.

## Outputs

- `maastricht_population_origins_2021.csv`: one row per CBS buurt-to-node allocation.
- `maastricht_population_origins_2021.yaml`: scenario-ready weighted origin list.
- `maastricht_population_origin_nodes.parquet`: aggregated origin-node model input.
- `origin_node_to_buurt.parquet`: origin-node to CBS buurt mapping for zone-risk analysis.
- `population_demand_audit.json`: machine-readable audit.
- `population_demand_audit.md`: human-readable audit.

## Current Model

- Weight variable: `{audit['weight_variable']}`
- Max nodes per zone: `{audit['spatial_allocation']['nodes_per_zone']}`
- Total weight: `{audit['total_weight']:.0f}`
- Zones used: `{audit['zones_used']}`
- Allocation rows: `{audit['allocation_rows']}`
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


def _density_per_km2(value: Any, area_m2: float) -> float | None:
    numeric = _number_or_none(value)
    if numeric is None or area_m2 <= 0:
        return None
    return round(numeric / (area_m2 / 1_000_000.0), 6)


def _zone_summary(mapped: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for zone_code, group in mapped.groupby("zone_code", sort=False):
        first = group.iloc[0]
        rows.append({
            "zone_code": zone_code,
            "zone_name": first["zone_name"],
            "weight": float(first["zone_weight"]),
            "selected_node_count": int(group["selected_node_id"].nunique()),
            "selected_nodes": ";".join(str(node_id) for node_id in group["selected_node_id"]),
        })
    return pd.DataFrame(rows)


def _dominant_weight_source(mapped: pd.DataFrame) -> str:
    counts = mapped["weight_source"].value_counts()
    return str(counts.index[0]) if len(counts) else "unknown"


if __name__ == "__main__":
    main()
