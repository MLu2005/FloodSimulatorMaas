"""
The final data assembly script for our network

This script takes the raw nodes and edges, merges in the water crossings and 
topological intersections we computed earlier, and guarantees we have a clean, 
strict schema for `nodes_clean.parquet` and `edges_clean.parquet` before the 
simulation engine ever touches them
"""
from pathlib import Path
from typing import Any

import pandas as pd


def normalize_scalar_like(value: Any) -> str | None:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except Exception:
        pass
    if isinstance(value, (list, tuple, set)):
        if len(value) == 0:
            return None
        return str(list(value))
    if isinstance(value, dict):
        if len(value) == 0:
            return None
        return str(value)
    text = str(value).strip()
    return text if text else None


def normalize_lower(value: Any) -> str:
    text = normalize_scalar_like(value)
    return text.lower() if text is not None else ""


def normalize_road_class(highway_value: Any) -> str:
    hw = normalize_lower(highway_value)

    if "motorway_link" in hw:
        return "motorway_link"
    if "motorway" in hw:
        return "motorway"
    if "trunk_link" in hw:
        return "trunk_link"
    if "trunk" in hw:
        return "trunk"
    if "primary_link" in hw:
        return "primary_link"
    if "primary" in hw:
        return "primary"
    if "secondary_link" in hw:
        return "secondary_link"
    if "secondary" in hw:
        return "secondary"
    if "tertiary_link" in hw:
        return "tertiary_link"
    if "tertiary" in hw:
        return "tertiary"
    if "living_street" in hw:
        return "living_street"
    if "unclassified" in hw:
        return "unclassified"
    if "residential" in hw:
        return "residential"
    if "busway" in hw:
        return "busway"

    return "other"


def require_columns(df: pd.DataFrame, required: list[str], df_name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise RuntimeError(f"{df_name} is missing required columns: {missing}")


def osm_tag_to_bool(value: Any) -> bool:
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass

    if isinstance(value, bool):
        return value

    if isinstance(value, (int, float)):
        return value != 0

    text = str(value).strip().lower()
    if text in {"", "none", "nan", "null", "no", "false", "0"}:
        return False
    if text in {"yes", "true", "1"}:
        return True

    return True


def classify_structure_semantics(row: pd.Series) -> str:
    #Figure out exactly what kind of bridge or crossing we're dealing with
    if row["bridge_osm_bool"] and row["crosses_water_bool"]:
        return "bridge_over_water"
    if row["bridge_osm_bool"] and not row["crosses_water_bool"]:
        return "bridge_nonwater"
    if (not row["bridge_osm_bool"]) and row["crosses_water_bool"]:
        return "water_crossing_unmapped"
    return "none"


def main() -> None:
  # Read all the loose data layers, run our integrity checks, and dump the final core files
    project_root = Path(__file__).resolve().parents[2]

    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    nodes_path = core_dir / "nodes.parquet"
    edges_path = core_dir / "edges.parquet"
    crossings_path = layers_dir / "road_water_crossings_agg.parquet"
    topo_nodes_path = layers_dir / "topological_nodes.parquet"

    print(f"[INFO] Using nodes file: {nodes_path}")
    print(f"[INFO] Using edges file: {edges_path}")
    print(f"[INFO] Using crossings file: {crossings_path}")
    print(f"[INFO] Using topo nodes file: {topo_nodes_path}")

    nodes = pd.read_parquet(nodes_path).copy()
    edges = pd.read_parquet(edges_path).copy()
    crossings = pd.read_parquet(crossings_path).copy()
    topo_nodes = pd.read_parquet(topo_nodes_path).copy()

    print("[INFO] Rebuilding clean final core...")

    require_columns(nodes, ["node_id", "x", "y"], "nodes")
    require_columns(edges, ["edge_id", "u", "v", "highway", "length"], "edges")
    require_columns(
        crossings,
        ["edge_id", "crosses_water_count_raw", "crosses_water_bool"],
        "crossings",
    )
    require_columns(topo_nodes, ["node_id", "node_class"], "topological_nodes")

    major_lookup = (
        topo_nodes[["node_id", "node_class"]]
        .drop_duplicates(subset=["node_id"])
        .assign(is_major_intersection=lambda df: df["node_class"].eq("major_intersection"))
        .set_index("node_id")["is_major_intersection"]
        .to_dict()
    )

    nodes["is_major_intersection"] = (
        nodes["node_id"].map(major_lookup).fillna(False).astype(bool)
    )
    nodes["exit_flag"] = False

    node_cols = [
        c for c in [
            "node_id",
            "x",
            "y",
            "geometry",
            "street_count",
            "node_class",
            "undirected_degree",
            "in_degree",
            "out_degree",
            "total_degree",
            "is_major_intersection",
            "exit_flag",
        ] if c in nodes.columns
    ]
    nodes_clean = nodes[node_cols].copy()

    required_numeric = [
        "length",
        "speed_kph",
        "lanes_est",
        "capacity_veh_per_hour",
        "service_capacity_vps",
        "storage_capacity_veh",
        "ff_time_sec",
    ]
    missing_numeric = [c for c in required_numeric if c not in edges.columns]
    if missing_numeric:
        raise RuntimeError(
            f"edges.parquet is missing required enriched numeric columns: {missing_numeric}"
        )

    edges["bridge_osm_raw"] = edges["bridge"] if "bridge" in edges.columns else None
    edges["tunnel_osm_raw"] = edges["tunnel"] if "tunnel" in edges.columns else None

    edges["bridge_osm_bool"] = edges["bridge_osm_raw"].apply(osm_tag_to_bool)
    edges["tunnel_osm_bool"] = edges["tunnel_osm_raw"].apply(osm_tag_to_bool)

    crossing_subset = crossings[
        ["edge_id", "crosses_water_count_raw", "crosses_water_bool"]
    ].drop_duplicates(subset=["edge_id"]).copy()

    drop_cross_cols = [
        c for c in edges.columns
        if c in {"crosses_water_count_raw", "crosses_water_bool"}
           or c.startswith("crosses_water_count_raw_")
           or c.startswith("crosses_water_bool_")
    ]
    if drop_cross_cols:
        edges = edges.drop(columns=drop_cross_cols, errors="ignore")

    edges = edges.merge(crossing_subset, on="edge_id", how="left")

    if "crosses_water_count_raw" not in edges.columns:
        raise RuntimeError("Merge failed: 'crosses_water_count_raw' missing after merging crossings agg")
    if "crosses_water_bool" not in edges.columns:
        raise RuntimeError("Merge failed: 'crosses_water_bool' missing after merging crossings agg")

    edges["crosses_water_count_raw"] = (
        pd.to_numeric(edges["crosses_water_count_raw"], errors="coerce")
        .fillna(0)
        .astype(int)
    )
    edges["crosses_water_bool"] = edges["crosses_water_bool"].eq(True)

    edges["structure_semantics"] = edges.apply(classify_structure_semantics, axis=1)
    edges["model_bridge_flag"] = edges["bridge_osm_bool"] | edges["crosses_water_bool"]
    edges["model_tunnel_flag"] = edges["tunnel_osm_bool"]

    edges["bridge"] = edges["bridge_osm_bool"]
    edges["tunnel"] = edges["tunnel_osm_bool"]
    edges["road_class"] = edges["highway"].apply(normalize_road_class)

    edge_cols = [
        c for c in [
            "edge_id", "u", "v", "key", "osmid", "geometry", "length", "highway",
            "road_class", "name", "oneway", "maxspeed", "speed_kph", "lanes_est",
            "capacity_veh_per_hour", "service_capacity_vps", "storage_capacity_veh",
            "ff_time_sec", "bridge", "tunnel", "bridge_osm_raw", "bridge_osm_bool",
            "tunnel_osm_raw", "tunnel_osm_bool", "crosses_water_count_raw",
            "crosses_water_bool", "structure_semantics", "model_bridge_flag",
            "model_tunnel_flag", "access", "ref",
        ] if c in edges.columns
    ]
    edges_clean = edges[edge_cols].copy()

    final_nodes_path = core_dir / "nodes_clean.parquet"
    final_edges_path = core_dir / "edges_clean.parquet"
    nodes_clean.to_parquet(final_nodes_path)
    edges_clean.to_parquet(final_edges_path)

    summary_path = processed_dir / "clean_final_core_summary.txt"
    summary_lines = [
        "CLEAN FINAL CORE SUMMARY",
        "",
        f"nodes_source={nodes_path.name}",
        f"edges_source={edges_path.name}",
        f"crossings_source={crossings_path.name}",
        f"topological_nodes_source={topo_nodes_path.name}",
        "",
        f"nodes_rows={len(nodes_clean)}",
        f"edges_rows={len(edges_clean)}",
        f"major_intersection_nodes={int(nodes_clean['is_major_intersection'].sum())}",
        f"bridge_osm_edges={int(edges_clean['bridge_osm_bool'].sum())}",
        f"tunnel_osm_edges={int(edges_clean['tunnel_osm_bool'].sum())}",
        f"crosses_water_edges={int(edges_clean['crosses_water_bool'].sum())}",
        f"water_count_gt_1={int((edges_clean['crosses_water_count_raw'] > 1).sum())}",
    ]
    summary_path.write_text("\n".join(summary_lines), encoding="utf-8")

    print()
    print(f"[INFO] major_intersection_nodes = {int(nodes_clean['is_major_intersection'].sum())}")
    print(f"[INFO] bridge_osm_edges = {int(edges_clean['bridge_osm_bool'].sum())}")
    print(f"[INFO] tunnel_osm_edges = {int(edges_clean['tunnel_osm_bool'].sum())}")
    print(f"[INFO] crosses_water_edges = {int(edges_clean['crosses_water_bool'].sum())}")
    print(f"[INFO] water_count_gt_1 = {int((edges_clean['crosses_water_count_raw'] > 1).sum())}")
    print()
    print(f"[OK] Saved clean nodes: {final_nodes_path}")
    print(f"[OK] Saved clean edges: {final_edges_path}")
    print(f"[OK] Saved summary: {summary_path}")


if __name__ == "__main__":
    main()