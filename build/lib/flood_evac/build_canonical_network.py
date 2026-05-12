"""
The Canonical Network Builder

This script fetches raw OpenStreetMap data for Maastricht, sanitizes the crazy 
array of OSM tags into strict, predictable types, estimates capacity and speed 
limits based on road types, and spits out clean Parquet files ready for the 
evacuation simulation engine
"""
from pathlib import Path
from typing import Any

import osmnx as ox
import pandas as pd
import geopandas as gpd


PLACE_NAME = "Maastricht, Limburg, Netherlands"


def normalize_scalar_like(value: Any) -> str | None:
    """
    Cleans up weird scalar values from OSM
    Sometimes OSM gives us lists, dicts, or pandas NaNs when we just want a string
    This flattens everything down to a simple string or None
    """
    if value is None:
        return None

    if isinstance(value, (list, tuple, set)):
        if len(value) == 0:
            return None
        return str(list(value))

    if isinstance(value, dict):
        if len(value) == 0:
            return None
        return str(value)

    try:
        if pd.isna(value):
            return None
    except TypeError:
        pass
    except ValueError:
        pass

    text = str(value).strip()
    if text == "":
        return None
    return text


def normalize_highway(value: Any) -> str | None:
    """
    Ensures the highway tag is a clean string
    If it's already a string list representation (like "['residential', 'unclassified']"),
    we leave it alone for now
    """
    text = normalize_scalar_like(value)
    if text is None:
        return None
    if text.startswith("[") and text.endswith("]"):
        return text
    return text


def parse_maxspeed_to_kph(value: Any) -> float | None:
    """
    Parses messy maxspeed strings into clean floats (kilometers per hour)

    Deals with lists, mph conversions, and plain integer strings
    """
    text = normalize_scalar_like(value)
    if text is None:
        return None

    text = text.lower()

    # handle list-like strings very simply for now
    if text.startswith("[") and text.endswith("]"):
        text = text.strip("[]").split(",")[0].strip().strip("'").strip('"').lower()

    # examples: "50", "30", "50 mph"
    parts = text.split()
    if not parts:
        return None

    first = parts[0]

    try:
        speed = float(first)
    except ValueError:
        return None

    if "mph" in text:
        speed *= 1.60934

    return speed


def estimate_lanes(value: Any, highway: Any) -> int:
    """
    Guesses the number of lanes based on the raw value or the highway type
    Defaults to 1 lane if we have absolutely no idea
    """
    text = normalize_scalar_like(value)

    if text is not None:
        if text.startswith("[") and text.endswith("]"):
            text = text.strip("[]").split(",")[0].strip().strip("'").strip('"')

        try:
            return max(1, int(float(text)))
        except ValueError:
            pass

    highway_text = normalize_scalar_like(highway)
    highway_text = highway_text.lower() if highway_text is not None else ""

    if "motorway" in highway_text:
        return 2
    if "trunk" in highway_text:
        return 2
    if "primary" in highway_text:
        return 2
    if "secondary" in highway_text:
        return 1
    if "tertiary" in highway_text:
        return 1
    return 1


def estimate_speed_kph(row: pd.Series) -> float:
    """
    Guesses the speed limit for an edge

    First tries to parse the explicit maxspeed tag. If that fails, it falls back
    to some sensible defaults based on the road class (motorway -> 100, residential -> 30)
    """
    parsed = parse_maxspeed_to_kph(row.get("maxspeed"))
    if parsed is not None:
        return parsed

    highway = normalize_scalar_like(row.get("highway"))
    highway = highway.lower() if highway is not None else ""

    if "motorway" in highway:
        return 100.0
    if "trunk" in highway:
        return 80.0
    if "primary" in highway:
        return 50.0
    if "secondary" in highway:
        return 50.0
    if "tertiary" in highway:
        return 40.0
    if "living_street" in highway:
        return 15.0
    if "residential" in highway:
        return 30.0

    return 30.0


def estimate_capacity_veh_per_hour(row: pd.Series) -> int:
    """
    Computes road capacity (vehicles per hour) based on lanes and road type

    Motorways can handle more cars per lane than tiny residential streets
    """
    lanes = int(row["lanes_est"])
    highway = normalize_scalar_like(row.get("highway"))
    highway = highway.lower() if highway is not None else ""

    if "motorway" in highway:
        base_per_lane = 1800
    elif "trunk" in highway or "primary" in highway:
        base_per_lane = 1400
    elif "secondary" in highway:
        base_per_lane = 1200
    elif "tertiary" in highway:
        base_per_lane = 1000
    else:
        base_per_lane = 600

    return lanes * base_per_lane


def sanitize_object_columns_for_parquet(df: pd.DataFrame) -> pd.DataFrame:
    """
    Parquet hates mixed types in columns. This forces all object columns
    to be strict pandas strings so pyarrow doesn't crash during export
    """
    df = df.copy()

    object_cols = df.select_dtypes(include=["object"]).columns
    for col in object_cols:
        df[col] = df[col].apply(normalize_scalar_like).astype("string")

    return df


def main() -> None:
    """
    Pulls OSM data, runs it through the sanitizer, computes structural properties,
    and drops the final Parquet files into the `data/processed/` directory
    """
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Downloading road network for canonical build: {PLACE_NAME}")
    graph = ox.graph_from_place(PLACE_NAME, network_type="drive")
    graph = ox.project_graph(graph)

    print("[INFO] Converting graph to GeoDataFrames")
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(graph)

    print("[INFO] Resetting indices to preserve topology columns")
    nodes_gdf = nodes_gdf.reset_index()
    edges_gdf = edges_gdf.reset_index()

    print("[INFO] Building canonical node table")
    nodes_canonical = nodes_gdf[["osmid", "x", "y", "street_count", "geometry"]].copy()
    nodes_canonical = nodes_canonical.rename(columns={"osmid": "node_id"})

    print("[INFO] Building canonical edge table")
    keep_cols = [
        "u",
        "v",
        "key",
        "osmid",
        "highway",
        "name",
        "oneway",
        "reversed",
        "length",
        "maxspeed",
        "lanes",
        "bridge",
        "tunnel",
        "junction",
        "access",
        "geometry",
    ]
    existing_cols = [c for c in keep_cols if c in edges_gdf.columns]
    edges_canonical = edges_gdf[existing_cols].copy()

    edges_canonical["edge_id"] = range(len(edges_canonical))
    edges_canonical["highway"] = edges_canonical["highway"].apply(normalize_highway)
    edges_canonical["speed_kph"] = edges_canonical.apply(estimate_speed_kph, axis=1)
    edges_canonical["lanes_est"] = edges_canonical.apply(
        lambda row: estimate_lanes(row.get("lanes"), row.get("highway")),
        axis=1,
    )
    edges_canonical["capacity_veh_per_hour"] = edges_canonical.apply(
        estimate_capacity_veh_per_hour,
        axis=1,
    )
    edges_canonical["ff_time_sec"] = (
            edges_canonical["length"] / (edges_canonical["speed_kph"] * 1000 / 3600)
    )

    ordered_cols = [
        "edge_id",
        "u",
        "v",
        "key",
        "osmid",
        "highway",
        "name",
        "oneway",
        "reversed",
        "length",
        "maxspeed",
        "speed_kph",
        "lanes",
        "lanes_est",
        "capacity_veh_per_hour",
        "bridge",
        "tunnel",
        "junction",
        "access",
        "ff_time_sec",
        "geometry",
    ]
    edges_canonical = edges_canonical[[c for c in ordered_cols if c in edges_canonical.columns]]

    print("[INFO] Sanitizing canonical tables for parquet export")
    nodes_canonical = sanitize_object_columns_for_parquet(nodes_canonical)
    edges_canonical = sanitize_object_columns_for_parquet(edges_canonical)

    print(f"[INFO] Canonical nodes: {len(nodes_canonical)}")
    print(f"[INFO] Canonical edges: {len(edges_canonical)}")

    nodes_path = processed_dir / "canonical_nodes.parquet"
    edges_path = processed_dir / "canonical_edges.parquet"

    print("[INFO] Saving canonical tables")
    nodes_canonical.to_parquet(nodes_path)
    edges_canonical.to_parquet(edges_path)

    print(f"[OK] Saved canonical nodes to: {nodes_path}")
    print(f"[OK] Saved canonical edges to: {edges_path}")

    print("[INFO] Summary")
    print(nodes_canonical.head(3).to_string())
    print(edges_canonical.head(3).to_string())


if __name__ == "__main__":
    main()