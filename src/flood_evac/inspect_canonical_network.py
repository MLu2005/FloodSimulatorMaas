from pathlib import Path

import pandas as pd


def print_section(title: str) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"

    nodes_path = processed_dir / "canonical_nodes.parquet"
    edges_path = processed_dir / "canonical_edges.parquet"

    print_section("LOADING CANONICAL DATA")
    nodes = pd.read_parquet(nodes_path)
    edges = pd.read_parquet(edges_path)

    print(f"Nodes shape: {nodes.shape}")
    print(f"Edges shape: {edges.shape}")

    print_section("NODE COLUMNS")
    for col in nodes.columns:
        print(f"- {col} | dtype={nodes[col].dtype}")

    print_section("EDGE COLUMNS")
    for col in edges.columns:
        print(f"- {col} | dtype={edges[col].dtype}")

    print_section("NODE SAMPLE")
    print(nodes.head(5).to_string())

    print_section("EDGE SAMPLE")
    print(edges.head(5).to_string())

    print_section("EDGE FIELD COMPLETENESS")
    important_cols = [
        "edge_id",
        "u",
        "v",
        "key",
        "osmid",
        "highway",
        "name",
        "oneway",
        "length",
        "maxspeed",
        "speed_kph",
        "lanes",
        "lanes_est",
        "capacity_veh_per_hour",
        "ff_time_sec",
        "geometry",
    ]

    for col in important_cols:
        if col in edges.columns:
            non_null = edges[col].notna().sum()
            print(f"{col}: {non_null}/{len(edges)} non-null")
        else:
            print(f"{col}: NOT PRESENT")

    print_section("HIGHWAY DISTRIBUTION")
    if "highway" in edges.columns:
        print(edges["highway"].value_counts(dropna=False).head(20).to_string())

    print_section("LANES_EST DISTRIBUTION")
    if "lanes_est" in edges.columns:
        print(edges["lanes_est"].value_counts(dropna=False).sort_index().to_string())

    print_section("ONEWAY DISTRIBUTION")
    if "oneway" in edges.columns:
        print(edges["oneway"].value_counts(dropna=False).to_string())

    print_section("SPEED SUMMARY")
    if "speed_kph" in edges.columns:
        print(edges["speed_kph"].describe().to_string())

    print_section("FREE-FLOW TIME SUMMARY")
    if "ff_time_sec" in edges.columns:
        print(edges["ff_time_sec"].describe().to_string())

    print_section("LENGTH SUMMARY")
    if "length" in edges.columns:
        print(edges["length"].describe().to_string())

    print_section("CAPACITY SUMMARY")
    if "capacity_veh_per_hour" in edges.columns:
        print(edges["capacity_veh_per_hour"].describe().to_string())

    print_section("BASIC CHECKS")
    if {"u", "v"}.issubset(edges.columns):
        same_uv = (edges["u"] == edges["v"]).sum()
        print(f"Self-loops (u == v): {same_uv}")

    if "edge_id" in edges.columns:
        unique_edge_ids = edges["edge_id"].nunique()
        print(f"Unique edge_id count: {unique_edge_ids}")

    print_section("SUMMARY")
    print("If this looks sensible, the next step is exit definition and first routing tests.")


if __name__ == "__main__":
    main()