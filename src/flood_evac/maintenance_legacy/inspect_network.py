from pathlib import Path

import pandas as pd


def print_section(title: str) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"

    nodes_path = processed_dir / "maastricht_nodes.parquet"
    edges_path = processed_dir / "maastricht_edges.parquet"

    print_section("LOADING DATA")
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

    print_section("MISSING VALUES IN EDGES")
    missing = edges.isna().sum().sort_values(ascending=False)
    print(missing[missing > 0].to_string())

    print_section("IMPORTANT EDGE FIELDS CHECK")
    candidate_fields = [
        "u",
        "v",
        "key",
        "osmid",
        "name",
        "highway",
        "oneway",
        "reversed",
        "length",
        "maxspeed",
        "lanes",
        "bridge",
        "tunnel",
        "junction",
        "access",
        "service",
        "geometry",
    ]

    for field in candidate_fields:
        if field in edges.columns:
            non_null = edges[field].notna().sum()
            print(f"{field}: present | non-null={non_null}/{len(edges)}")
        else:
            print(f"{field}: NOT PRESENT")

    print_section("HIGHWAY VALUE COUNTS")
    if "highway" in edges.columns:
        print(edges["highway"].value_counts(dropna=False).head(20).to_string())

    print_section("ONEWAY VALUE COUNTS")
    if "oneway" in edges.columns:
        print(edges["oneway"].value_counts(dropna=False).to_string())

    print_section("SUMMARY")
    print("Use this output to decide the canonical node/edge schema for the project.")


if __name__ == "__main__":
    main()