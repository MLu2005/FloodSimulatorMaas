from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd
import geopandas as gpd
from shapely.geometry import Polygon


# FINAL prototype area (same area as accepted)
POLYGON_COORDS = [
    (5.620, 50.888),  # 1 top-left
    (5.640, 50.894),  # 2 top
    (5.684, 50.892),  # 3 top-right
    (5.724, 50.882),  # 4 right-upper
    (5.737, 50.846),  # 5 right-mid
    (5.735, 50.812),  # 6 right-lower
    (5.720, 50.795),  # 7 lower-right  (+ trochę wyżej)
    (5.704, 50.789),  # 8 bottom-right (+ trochę wyżej)
    (5.688, 50.793),  # 9 bottom-mid-right (+ trochę wyżej)
    (5.670, 50.801),  # 10 bottom-mid-left (+ trochę wyżej)
    (5.648, 50.812),  # 11 left-lower
    (5.632, 50.832),  # 12 left-mid
    (5.620, 50.850),  # 13 left-upper
    (5.620, 50.888),  # close
]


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
    if text == "":
        return None
    return text


def sanitize_for_parquet(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    object_cols = df.select_dtypes(include=["object"]).columns
    for col in object_cols:
        df[col] = df[col].apply(normalize_scalar_like).astype("string")
    return df


def parse_maxspeed_to_kph(value: Any) -> float | None:
    text = normalize_scalar_like(value)
    if text is None:
        return None

    text = text.lower()

    if text.startswith("[") and text.endswith("]"):
        first = text.strip("[]").split(",")[0].strip().strip("'").strip('"').lower()
        text = first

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


def estimate_speed_kph(highway: Any, maxspeed: Any) -> float:
    parsed = parse_maxspeed_to_kph(maxspeed)
    if parsed is not None:
        return parsed

    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        return 100.0
    if "trunk" in hw:
        return 80.0
    if "primary" in hw:
        return 50.0
    if "secondary" in hw:
        return 50.0
    if "tertiary" in hw:
        return 40.0
    if "living_street" in hw:
        return 15.0
    if "residential" in hw:
        return 30.0
    if "unclassified" in hw:
        return 30.0

    return 30.0


def estimate_lanes(raw_lanes: Any, highway: Any) -> int:
    text = normalize_scalar_like(raw_lanes)

    if text is not None:
        if text.startswith("[") and text.endswith("]"):
            text = text.strip("[]").split(",")[0].strip().strip("'").strip('"')
        try:
            return max(1, int(float(text)))
        except ValueError:
            pass

    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        return 2
    if "trunk" in hw:
        return 2
    if "primary" in hw:
        return 2
    if "secondary" in hw:
        return 1
    if "tertiary" in hw:
        return 1

    return 1


def estimate_capacity_veh_per_hour(highway: Any, lanes_est: int) -> int:
    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        base_per_lane = 1800
    elif "trunk" in hw or "primary" in hw:
        base_per_lane = 1400
    elif "secondary" in hw:
        base_per_lane = 1200
    elif "tertiary" in hw:
        base_per_lane = 1000
    else:
        base_per_lane = 600

    return int(lanes_est * base_per_lane)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    ox.settings.http_user_agent = "flood-evac-prototype/1.0"
    ox.settings.use_cache = True
    ox.settings.log_console = True

    print("[INFO] Building final prototype polygon...")
    polygon = Polygon(POLYGON_COORDS)
    if not polygon.is_valid:
        raise RuntimeError("Polygon is invalid")

    polygon_gdf = gpd.GeoDataFrame(
        {"name": ["prototype_area_v1"]},
        geometry=[polygon],
        crs="EPSG:4326",
    )
    polygon_path = processed_dir / "prototype_area_v1.geojson"
    polygon_gdf.to_file(polygon_path, driver="GeoJSON")
    print(f"[OK] Saved polygon: {polygon_path}")

    print("[INFO] Downloading drivable graph...")
    graph = ox.graph_from_polygon(
        polygon,
        network_type="drive",
        simplify=True,
    )

    print("[INFO] Projecting graph...")
    graph = ox.project_graph(graph)

    print("[INFO] Converting to GeoDataFrames...")
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(graph)

    print(f"[INFO] Raw nodes: {len(nodes_gdf)}")
    print(f"[INFO] Raw edges: {len(edges_gdf)}")

    # Save raw projected exports
    raw_nodes = sanitize_for_parquet(nodes_gdf.reset_index())
    raw_edges = sanitize_for_parquet(edges_gdf.reset_index())

    raw_nodes_path = processed_dir / "prototype_nodes.parquet"
    raw_edges_path = processed_dir / "prototype_edges.parquet"

    raw_nodes.to_parquet(raw_nodes_path)
    raw_edges.to_parquet(raw_edges_path)

    print(f"[OK] Saved raw nodes: {raw_nodes_path}")
    print(f"[OK] Saved raw edges: {raw_edges_path}")

    # Build canonical nodes
    nodes_reset = nodes_gdf.reset_index()
    nodes_canonical = nodes_reset[["osmid", "x", "y", "street_count", "geometry"]].copy()
    nodes_canonical = nodes_canonical.rename(columns={"osmid": "node_id"})

    # Build canonical edges
    edges_reset = edges_gdf.reset_index()

    keep_cols = [
        "u", "v", "key", "osmid", "highway", "name", "oneway", "reversed",
        "length", "maxspeed", "lanes", "bridge", "tunnel", "junction",
        "access", "ref", "width", "geometry",
    ]
    existing_cols = [c for c in keep_cols if c in edges_reset.columns]
    edges_canonical = edges_reset[existing_cols].copy()

    edges_canonical["edge_id"] = range(len(edges_canonical))
    edges_canonical["speed_kph"] = edges_canonical.apply(
        lambda row: estimate_speed_kph(row.get("highway"), row.get("maxspeed")),
        axis=1,
    )
    edges_canonical["lanes_est"] = edges_canonical.apply(
        lambda row: estimate_lanes(row.get("lanes"), row.get("highway")),
        axis=1,
    )
    edges_canonical["capacity_veh_per_hour"] = edges_canonical.apply(
        lambda row: estimate_capacity_veh_per_hour(row.get("highway"), int(row["lanes_est"])),
        axis=1,
    )
    edges_canonical["ff_time_sec"] = (
            edges_canonical["length"] / (edges_canonical["speed_kph"] * 1000 / 3600)
    )

    ordered_cols = [
        "edge_id", "u", "v", "key", "osmid", "highway", "name", "oneway", "reversed",
        "length", "maxspeed", "speed_kph", "lanes", "lanes_est",
        "capacity_veh_per_hour", "bridge", "tunnel", "junction",
        "access", "ref", "width", "ff_time_sec", "geometry",
    ]
    edges_canonical = edges_canonical[[c for c in ordered_cols if c in edges_canonical.columns]]

    nodes_canonical = sanitize_for_parquet(nodes_canonical)
    edges_canonical = sanitize_for_parquet(edges_canonical)

    canonical_nodes_path = processed_dir / "canonical_nodes.parquet"
    canonical_edges_path = processed_dir / "canonical_edges.parquet"

    nodes_canonical.to_parquet(canonical_nodes_path)
    edges_canonical.to_parquet(canonical_edges_path)

    print(f"[OK] Saved canonical nodes: {canonical_nodes_path}")
    print(f"[OK] Saved canonical edges: {canonical_edges_path}")

    # Preview
    print("[INFO] Saving preview...")
    fig, ax = ox.plot_graph(
        graph,
        show=False,
        close=False,
        bgcolor="white",
        node_size=0,
        edge_linewidth=0.4,
    )
    preview_path = processed_dir / "prototype_network_preview.png"
    fig.savefig(preview_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"[OK] Saved preview: {preview_path}")

    # Note
    note_path = processed_dir / "prototype_area_note.txt"
    note_text = (
        "Prototype study area v1\n"
        "- custom polygon, not municipality boundary\n"
        "- includes Maastricht core, Borgharen/Limmel, east side\n"
        "- west and southwest manually clipped\n"
        "- intended for prototype evacuation routing baseline\n"
    )
    note_path.write_text(note_text, encoding="utf-8")
    print(f"[OK] Saved note: {note_path}")


if __name__ == "__main__":
    main()