from pathlib import Path

import pandas as pd


def fail(msg: str) -> None:
    raise RuntimeError(msg)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"

    nodes = pd.read_parquet(core_dir / "nodes.parquet")
    edges = pd.read_parquet(core_dir / "edges.parquet")
    nodes_clean = pd.read_parquet(core_dir / "nodes_clean.parquet")
    edges_clean = pd.read_parquet(core_dir / "edges_clean.parquet")

    crossings = pd.read_parquet(layers_dir / "road_water_crossings.parquet")
    crossings_agg = pd.read_parquet(layers_dir / "road_water_crossings_agg.parquet")
    topo_nodes = pd.read_parquet(layers_dir / "topological_nodes.parquet")

    print("[INFO] Running QA checks...")
    print()

    # -----------------------------
    # Basic counts
    # -----------------------------
    print(f"[INFO] edges rows = {len(edges)}")
    print(f"[INFO] nodes rows = {len(nodes)}")
    print(f"[INFO] edges_clean rows = {len(edges_clean)}")
    print(f"[INFO] nodes_clean rows = {len(nodes_clean)}")

    if len(edges) != len(edges_clean):
        fail("edges and edges_clean row counts differ")

    if len(nodes) != len(nodes_clean):
        fail("nodes and nodes_clean row counts differ")

    # -----------------------------
    # Crossing QA
    # -----------------------------
    raw_rel = len(crossings)
    crossing_edges = int(crossings_agg["crosses_water_bool"].sum())
    max_cross = int(crossings_agg["crosses_water_count_raw"].max())
    gt1 = int((crossings_agg["crosses_water_count_raw"] > 1).sum())

    print()
    print(f"[INFO] raw crossing relations = {raw_rel}")
    print(f"[INFO] unique crossing edges = {crossing_edges}")
    print(f"[INFO] max crossing count = {max_cross}")
    print(f"[INFO] crossing count > 1 = {gt1}")

    if raw_rel <= crossing_edges:
        fail("raw crossing relations should be greater than unique crossing edges")

    if max_cross <= 1:
        fail("max crossing count should be > 1")

    if gt1 <= 0:
        fail("expected some edges with crossing count > 1")

    # hard expected crossing values
    if raw_rel != 113:
        fail(f"raw crossing relations mismatch: expected 113, got {raw_rel}")
    if crossing_edges != 69:
        fail(f"unique crossing edges mismatch: expected 69, got {crossing_edges}")
    if gt1 != 39:
        fail(f"crossing count > 1 mismatch: expected 39, got {gt1}")

    # -----------------------------
    # Topology QA
    # -----------------------------
    topo_counts = topo_nodes["node_class"].value_counts().to_dict()

    print()
    print("[INFO] topology counts:")
    for key in ["intersection", "major_intersection", "connector", "endpoint"]:
        print(f"  - {key}: {int(topo_counts.get(key, 0))}")

    expected_topology = {
        "intersection": 3073,
        "major_intersection": 607,
        "connector": 142,
        "endpoint": 547,
    }

    for key, expected in expected_topology.items():
        actual = int(topo_counts.get(key, 0))
        if actual != expected:
            fail(f"topology mismatch for {key}: expected {expected}, got {actual}")

    # -----------------------------
    # Core-vs-layers consistency
    # -----------------------------
    if "water_crossing_count" in edges.columns:
        merged_edges = edges[["edge_id", "water_crossing_count"]].merge(
            crossings_agg[["edge_id", "crosses_water_count_raw"]],
            on="edge_id",
            how="left",
        )
        merged_edges["crosses_water_count_raw"] = (
            merged_edges["crosses_water_count_raw"].fillna(0).astype(int)
        )
        mism = (merged_edges["water_crossing_count"] != merged_edges["crosses_water_count_raw"]).sum()
        print()
        print(f"[INFO] edge crossing mismatches core vs layers = {int(mism)}")
        if int(mism) != 0:
            fail("core edges.parquet is not synchronized with crossings agg")

    if "node_class" in nodes.columns:
        merged_nodes = nodes[["node_id", "node_class"]].merge(
            topo_nodes[["node_id", "node_class"]].drop_duplicates(subset=["node_id"]),
            on="node_id",
            how="left",
            suffixes=("_core", "_topo"),
        )
        mism = (merged_nodes["node_class_core"] != merged_nodes["node_class_topo"]).sum()
        print(f"[INFO] node class mismatches core vs topo = {int(mism)}")
        if int(mism) != 0:
            fail("core nodes.parquet is not synchronized with topological_nodes")

    # -----------------------------
    # Clean semantics QA
    # -----------------------------
    bridge_osm_edges = int(edges_clean["bridge_osm_bool"].sum())
    tunnel_osm_edges = int(edges_clean["tunnel_osm_bool"].sum())
    crosses_water_edges = int(edges_clean["crosses_water_bool"].sum())
    water_count_gt_1 = int((edges_clean["crosses_water_count_raw"] > 1).sum())

    print()
    print(f"[INFO] bridge_osm_edges = {bridge_osm_edges}")
    print(f"[INFO] tunnel_osm_edges = {tunnel_osm_edges}")
    print(f"[INFO] crosses_water_edges = {crosses_water_edges}")
    print(f"[INFO] water_count_gt_1 = {water_count_gt_1}")

    # hard checks that should still hold
    if crosses_water_edges != 69:
        fail(f"crosses_water_edges mismatch: expected 69, got {crosses_water_edges}")
    if water_count_gt_1 != 39:
        fail(f"water_count_gt_1 mismatch: expected 39, got {water_count_gt_1}")

    # snapshot-tolerant checks for bridge/tunnel
    if bridge_osm_edges <= 0:
        fail("bridge_osm_edges should be > 0")
    if tunnel_osm_edges <= 0:
        fail("tunnel_osm_edges should be > 0")

    # optional reasonable ranges for Maastricht current snapshot
    if not (100 <= bridge_osm_edges <= 160):
        fail(f"bridge_osm_edges outside expected range: got {bridge_osm_edges}")
    if not (40 <= tunnel_osm_edges <= 80):
        fail(f"tunnel_osm_edges outside expected range: got {tunnel_osm_edges}")

    structure_counts = edges_clean["structure_semantics"].value_counts().to_dict()
    print()
    print("[INFO] structure_semantics counts:")
    for key, value in structure_counts.items():
        print(f"  - {key}: {value}")

    required_classes = {"none", "bridge_over_water", "bridge_nonwater", "water_crossing_unmapped"}
    missing_classes = [c for c in required_classes if c not in structure_counts]
    if missing_classes:
        fail(f"Missing structure_semantics classes: {missing_classes}")

    if structure_counts.get("bridge_over_water", 0) <= 0:
        fail("Expected bridge_over_water > 0")
    if structure_counts.get("bridge_nonwater", 0) <= 0:
        fail("Expected bridge_nonwater > 0")
    if structure_counts.get("water_crossing_unmapped", 0) <= 0:
        fail("Expected water_crossing_unmapped > 0")

    print()
    print("[OK] All QA checks passed.")


if __name__ == "__main__":
    main()