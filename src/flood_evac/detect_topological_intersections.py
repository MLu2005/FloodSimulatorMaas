from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd


def main() -> None:

    project_root = Path(__file__).resolve().parents[2]
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    processed_dir = project_root / "data" / "processed"

    nodes = pd.read_parquet(core_dir / "nodes.parquet")
    edges = pd.read_parquet(core_dir / "edges.parquet")

    print("[INFO] Building graph from canonical edges...")
    g = nx.MultiDiGraph()

    for _, row in edges.iterrows():
        u = int(row["u"])
        v = int(row["v"])

        g.add_node(u)
        g.add_node(v)

        g.add_edge(
            u,
            v,
            edge_id=int(row["edge_id"]),
            length=float(row["length"]),
            highway=row.get("highway"),
            name=row.get("name"),
        )

    ug = g.to_undirected()
    node_lookup = nodes.set_index("node_id")

    rows = []
    for node_id in ug.nodes():
        if node_id not in node_lookup.index:
            continue

        undeg = int(ug.degree(node_id))
        indeg = int(g.in_degree(node_id))
        outdeg = int(g.out_degree(node_id))
        total_deg = indeg + outdeg

        street_count = (
            int(node_lookup.loc[node_id, "street_count"])
            if pd.notna(node_lookup.loc[node_id, "street_count"])
            else None
        )

        if undeg >= 4:
            node_class = "major_intersection"
        elif undeg == 3:
            node_class = "intersection"
        elif undeg == 2:
            node_class = "connector"
        else:
            node_class = "endpoint"

        rows.append(
            {
                "node_id": int(node_id),
                "x": float(node_lookup.loc[node_id, "x"]),
                "y": float(node_lookup.loc[node_id, "y"]),
                "street_count": street_count,
                "undirected_degree": undeg,
                "in_degree": indeg,
                "out_degree": outdeg,
                "total_degree": total_deg,
                "node_class": node_class,
            }
        )

    topo = pd.DataFrame(rows)

    intersections = topo[topo["node_class"].isin(["intersection", "major_intersection"])].copy()
    major = topo[topo["node_class"] == "major_intersection"].copy()

    topo_path = layers_dir / "topological_nodes.parquet"
    intersections_path = layers_dir / "topological_intersections.parquet"
    preview_path = processed_dir / "topological_nodes_preview.csv"

    topo.to_parquet(topo_path)
    intersections.to_parquet(intersections_path)
    topo.to_csv(preview_path, index=False)

    print(f"[INFO] Total nodes in topology table: {len(topo)}")
    print(f"[INFO] Intersections: {len(intersections)}")
    print(f"[INFO] Major intersections: {len(major)}")
    print()
    print(topo["node_class"].value_counts().to_string())
    print()
    print(f"[OK] Saved: {topo_path}")
    print(f"[OK] Saved: {intersections_path}")
    print(f"[OK] Saved: {preview_path}")

    fig, ax = plt.subplots(figsize=(12, 12))

    ax.scatter(nodes["x"], nodes["y"], s=1, alpha=0.05, label="all nodes")

    if not intersections.empty:
        normal_inter = intersections[intersections["node_class"] == "intersection"]
        ax.scatter(normal_inter["x"], normal_inter["y"], s=10, alpha=0.75, label="intersection")

    if not major.empty:
        ax.scatter(major["x"], major["y"], s=18, alpha=0.9, label="major_intersection")

    ax.set_title("Prototype area: topological intersections")
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    ax.legend()

    out_plot = processed_dir / "topological_intersections_map.png"
    fig.savefig(out_plot, dpi=220, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Saved map: {out_plot}")


if __name__ == "__main__":
    main()