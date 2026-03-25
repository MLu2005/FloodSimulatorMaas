from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd


PLACE_NAME = "Maastricht, Limburg, Netherlands"


def to_safe_string(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (list, tuple, set, dict)):
        return str(value)
    return value


def sanitize_for_parquet(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    object_cols = df.select_dtypes(include=["object"]).columns
    for col in object_cols:
        df[col] = df[col].apply(to_safe_string)
        df[col] = df[col].astype("string")

    return df


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Downloading road network for: {PLACE_NAME}")

    graph = ox.graph_from_place(PLACE_NAME, network_type="drive")

    print("[INFO] Projecting graph to metric CRS")
    graph = ox.project_graph(graph)

    print("[INFO] Converting graph to GeoDataFrames")
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(graph)

    print(f"[INFO] Nodes: {len(nodes_gdf)}")
    print(f"[INFO] Edges: {len(edges_gdf)}")

    print("[INFO] Sanitizing data for parquet export")
    nodes_safe = sanitize_for_parquet(nodes_gdf)
    edges_safe = sanitize_for_parquet(edges_gdf)

    nodes_path = processed_dir / "maastricht_nodes.parquet"
    edges_path = processed_dir / "maastricht_edges.parquet"

    nodes_safe.to_parquet(nodes_path)
    edges_safe.to_parquet(edges_path)

    print(f"[OK] Saved nodes to: {nodes_path}")
    print(f"[OK] Saved edges to: {edges_path}")

    fig, ax = ox.plot_graph(
        graph,
        show=False,
        close=False,
        bgcolor="white",
        node_size=0,
        edge_linewidth=0.4,
    )

    preview_path = processed_dir / "maastricht_network_preview.png"
    fig.savefig(preview_path, dpi=200, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Saved preview image to: {preview_path}")


if __name__ == "__main__":
    main()