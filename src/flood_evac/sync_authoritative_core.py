from pathlib import Path
from datetime import datetime
import shutil

import pandas as pd


def require_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise RuntimeError(f"{name} missing required columns: {missing}")


def backup_file(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}__backup_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    backup_dir = project_root / "data" / "archive" / "backups"

    nodes_path = core_dir / "nodes.parquet"
    edges_path = core_dir / "edges.parquet"
    crossings_agg_path = layers_dir / "road_water_crossings_agg.parquet"
    topo_nodes_path = layers_dir / "topological_nodes.parquet"

    print(f"[INFO] nodes: {nodes_path}")
    print(f"[INFO] edges: {edges_path}")
    print(f"[INFO] crossings agg: {crossings_agg_path}")
    print(f"[INFO] topo nodes: {topo_nodes_path}")

    nodes = pd.read_parquet(nodes_path).copy()
    edges = pd.read_parquet(edges_path).copy()
    crossings_agg = pd.read_parquet(crossings_agg_path).copy()
    topo_nodes = pd.read_parquet(topo_nodes_path).copy()

    require_columns(nodes, ["node_id"], "nodes")
    require_columns(edges, ["edge_id"], "edges")
    require_columns(
        crossings_agg,
        ["edge_id", "crosses_water_count_raw", "crosses_water_bool"],
        "crossings_agg",
    )
    require_columns(
        topo_nodes,
        ["node_id", "node_class", "street_count", "undirected_degree", "in_degree", "out_degree", "total_degree"],
        "topological_nodes",
    )

    nodes_backup = backup_file(nodes_path, backup_dir)
    edges_backup = backup_file(edges_path, backup_dir)

    print(f"[OK] Backup nodes -> {nodes_backup}")
    print(f"[OK] Backup edges -> {edges_backup}")

    # ------------------------------------------------------------------
    # Sync edges.parquet from crossings agg
    # ------------------------------------------------------------------
    crossing_subset = crossings_agg[
        ["edge_id", "crosses_water_count_raw", "crosses_water_bool"]
    ].drop_duplicates(subset=["edge_id"]).copy()

    edges = edges.drop(
        columns=[
            c for c in [
                "crosses_water_count_raw",
                "crosses_water_bool",
                "water_crossing_count",
                "is_water_crossing_candidate",
            ]
            if c in edges.columns
        ],
        errors="ignore",
    )

    edges = edges.merge(crossing_subset, on="edge_id", how="left")

    edges["crosses_water_count_raw"] = (
        pd.to_numeric(edges["crosses_water_count_raw"], errors="coerce")
        .fillna(0)
        .astype(int)
    )
    edges["crosses_water_bool"] = edges["crosses_water_bool"].eq(True)

    # backward-compatible helper fields in core
    edges["water_crossing_count"] = edges["crosses_water_count_raw"]
    edges["is_water_crossing_candidate"] = edges["crosses_water_bool"]

    # ------------------------------------------------------------------
    # Sync nodes.parquet from topological_nodes
    # ------------------------------------------------------------------
    topo_subset = topo_nodes[
        [
            "node_id",
            "node_class",
            "street_count",
            "undirected_degree",
            "in_degree",
            "out_degree",
            "total_degree",
        ]
    ].drop_duplicates(subset=["node_id"]).copy()

    # remove any old topo-derived columns first, including old street_count
    nodes = nodes.drop(
        columns=[
            c for c in [
                "node_class",
                "street_count",
                "is_major_intersection",
                "undirected_degree",
                "in_degree",
                "out_degree",
                "total_degree",
            ]
            if c in nodes.columns
        ],
        errors="ignore",
    )

    nodes = nodes.merge(topo_subset, on="node_id", how="left")

    nodes["is_major_intersection"] = nodes["node_class"].eq("major_intersection")

    # ------------------------------------------------------------------
    # Save authoritative core
    # ------------------------------------------------------------------
    edges.to_parquet(edges_path)
    nodes.to_parquet(nodes_path)

    print()
    print("[OK] Saved synced core files")
    print(f"[OK] edges -> {edges_path}")
    print(f"[OK] nodes -> {nodes_path}")
    print()
    print(f"[INFO] edges rows = {len(edges)}")
    print(f"[INFO] nodes rows = {len(nodes)}")
    print(f"[INFO] crossing edges = {int(edges['crosses_water_bool'].sum())}")
    print(f"[INFO] crossing count > 1 = {int((edges['crosses_water_count_raw'] > 1).sum())}")
    print(f"[INFO] major_intersection nodes = {int(nodes['is_major_intersection'].sum())}")


if __name__ == "__main__":
    main()