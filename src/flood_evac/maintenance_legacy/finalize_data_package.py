from pathlib import Path
import hashlib
import json
import shutil
from typing import Any

import pandas as pd
import geopandas as gpd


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


def is_bridge_tag(value: Any) -> bool:
    return normalize_lower(value) in {"yes", "viaduct", "movable", "true", "1"}


def is_tunnel_tag(value: Any) -> bool:
    return normalize_lower(value) in {"yes", "building_passage", "covered", "culvert", "true", "1"}


def is_junction_tag(value: Any) -> bool:
    return normalize_lower(value) in {"roundabout", "circular", "intersection"}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def safe_move(src: Path, dst: Path) -> None:
    if src.exists():
        ensure_dir(dst.parent)
        if dst.exists():
            dst.unlink()
        shutil.move(str(src), str(dst))


def safe_copy(src: Path, dst: Path) -> None:
    if src.exists():
        ensure_dir(dst.parent)
        shutil.copy2(src, dst)


def write_data_dictionary(path: Path) -> None:
    text = """
DATA DICTIONARY — MAASTRICHT PROTOTYPE V1 (FINALIZED)

1. data/core/nodes.parquet
Core node table used by the simulation engine.

Columns:
- node_id: stable node identifier from canonical graph
- x: projected x coordinate (EPSG:32631)
- y: projected y coordinate (EPSG:32631)
- street_count: number of incident undirected street segments at node
- geometry: node point geometry
- undirected_degree: undirected degree in graph topology
- in_degree: directed in-degree
- out_degree: directed out-degree
- total_degree: in_degree + out_degree
- node_class: endpoint / connector / intersection / major_intersection
- is_intersection: True if node_class is intersection or major_intersection
- is_major_intersection: True if node_class is major_intersection

2. data/core/edges.parquet
Core edge table used by the simulation engine.

Columns:
- edge_id: stable edge identifier
- u: start node id
- v: end node id
- key: OSMnx multigraph edge key
- osmid: original OSM way id(s)
- highway: OSM road class
- name: road name if available
- oneway: whether edge is one-way
- reversed: reverse metadata if present
- length: edge length in meters
- maxspeed: raw OSM maxspeed tag
- speed_kph: final speed used in preprocessing
- imputed_speed_flag: True if speed was imputed heuristically
- lanes: raw OSM lane tag
- lanes_est: final lane count used in preprocessing
- imputed_lanes_flag: True if lane count was imputed heuristically
- capacity_veh_per_hour: estimated service capacity per hour
- imputed_capacity_flag: True because capacity is heuristic-derived
- service_capacity_vps: service capacity in vehicles per second
- storage_capacity_veh: estimated queue storage on edge
- bridge: raw OSM bridge tag
- tunnel: raw OSM tunnel tag
- junction: raw OSM junction tag
- access: raw OSM access tag
- ref: raw OSM reference tag
- width: raw OSM width tag
- ff_time_sec: free-flow travel time in seconds
- geometry: edge geometry
- has_bridge_tag: boolean helper derived from raw bridge tag
- has_tunnel_tag: boolean helper derived from raw tunnel tag
- has_junction_tag: boolean helper derived from raw junction tag
- is_water_crossing_candidate: True if edge intersects water layer
- water_crossing_count: number of water-feature intersections for edge

3. data/layers/water.parquet
Auxiliary water layer.
- waterway
- natural
- name
- geometry

4. data/layers/road_water_crossings.parquet
Auxiliary road-water crossing candidate layer.
- edge_id
- u
- v
- osmid
- name
- highway
- geometry
- plus inherited edge attributes

5. data/layers/topological_nodes.parquet
Full topological node layer.
- node_id
- x
- y
- street_count
- undirected_degree
- in_degree
- out_degree
- total_degree
- node_class

6. data/layers/topological_intersections.parquet
Filtered topological node layer for intersections only.

IMPORTANT NOTES
- data/core/nodes.parquet and data/core/edges.parquet are the stable engine contract
- water, crossings, topology, and future AHN are auxiliary overlay layers
- raw OSM bridge/tunnel/junction tags are retained but are not treated as complete ground truth
""".strip()
    path.write_text(text, encoding="utf-8")


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]

    processed_dir = project_root / "data" / "processed"
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    archive_dir = project_root / "data" / "archive" / "deprecated"
    previews_dir = project_root / "outputs" / "previews"
    reports_dir = project_root / "outputs" / "reports"

    for d in [core_dir, layers_dir, archive_dir, previews_dir, reports_dir]:
        ensure_dir(d)

    # current working files
    canonical_nodes_path = processed_dir / "canonical_nodes.parquet"
    canonical_edges_path = processed_dir / "canonical_edges.parquet"
    area_path = processed_dir / "prototype_area_v1.geojson"
    water_path = processed_dir / "prototype_water_projected.parquet"
    crossings_path = processed_dir / "road_water_crossings.parquet"
    topo_nodes_path = processed_dir / "topological_nodes.parquet"
    topo_intersections_path = processed_dir / "topological_intersections.parquet"

    required = [
        canonical_nodes_path,
        canonical_edges_path,
        area_path,
        water_path,
        crossings_path,
        topo_nodes_path,
        topo_intersections_path,
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError("Missing required files:\n" + "\n".join(missing))

    print("[INFO] Loading canonical and auxiliary layers...")
    nodes = pd.read_parquet(canonical_nodes_path).copy()
    edges = pd.read_parquet(canonical_edges_path).copy()
    crossings = pd.read_parquet(crossings_path).copy()
    topo_nodes = pd.read_parquet(topo_nodes_path).copy()

    print("[INFO] Fusing crossing and structure flags into canonical edges...")
    edges["has_bridge_tag"] = edges["bridge"].apply(is_bridge_tag) if "bridge" in edges.columns else False
    edges["has_tunnel_tag"] = edges["tunnel"].apply(is_tunnel_tag) if "tunnel" in edges.columns else False
    edges["has_junction_tag"] = edges["junction"].apply(is_junction_tag) if "junction" in edges.columns else False

    if "edge_id" not in crossings.columns:
        raise RuntimeError("road_water_crossings.parquet has no edge_id column")

    crossing_counts = (
        crossings.groupby("edge_id")
        .size()
        .reset_index(name="water_crossing_count")
    )

    edges = edges.merge(crossing_counts, on="edge_id", how="left")
    edges["water_crossing_count"] = edges["water_crossing_count"].fillna(0).astype(int)
    edges["is_water_crossing_candidate"] = edges["water_crossing_count"] > 0

    print("[INFO] Fusing topology fields into canonical nodes...")
    topo_keep = [
        c for c in [
            "node_id", "undirected_degree", "in_degree", "out_degree",
            "total_degree", "node_class"
        ] if c in topo_nodes.columns
    ]
    topo_for_merge = topo_nodes[topo_keep].drop_duplicates(subset=["node_id"])
    nodes = nodes.merge(topo_for_merge, on="node_id", how="left")

    nodes["is_intersection"] = nodes["node_class"].isin(["intersection", "major_intersection"])
    nodes["is_major_intersection"] = nodes["node_class"].eq("major_intersection")

    # write final fused core
    core_nodes_path = core_dir / "nodes.parquet"
    core_edges_path = core_dir / "edges.parquet"
    study_area_path = core_dir / "study_area.geojson"
    manifest_path = core_dir / "preprocessing_manifest.json"
    dict_path = core_dir / "data_dictionary.txt"

    print("[INFO] Saving final core package...")
    nodes.to_parquet(core_nodes_path)
    edges.to_parquet(core_edges_path)
    safe_copy(area_path, study_area_path)

    manifest = {
        "dataset_name": "maastricht_prototype_v1",
        "description": "Finalized prototype evacuation preprocessing package for Maastricht custom study area",
        "coordinate_reference_system": "EPSG:32631",
        "core_contract": {
            "nodes_file": "data/core/nodes.parquet",
            "edges_file": "data/core/edges.parquet",
            "study_area_file": "data/core/study_area.geojson",
            "data_dictionary_file": "data/core/data_dictionary.txt",
        },
        "auxiliary_layers": {
            "water_file": "data/layers/water.parquet",
            "road_water_crossings_file": "data/layers/road_water_crossings.parquet",
            "topological_nodes_file": "data/layers/topological_nodes.parquet",
            "topological_intersections_file": "data/layers/topological_intersections.parquet",
            "future_ahn_note": "AHN/elevation should remain a separate overlay layer keyed by edge_id",
        },
        "network_summary": {
            "node_count": int(len(nodes)),
            "edge_count": int(len(edges)),
            "water_crossing_edges": int(edges["is_water_crossing_candidate"].sum()),
            "bridge_tag_edges": int(edges["has_bridge_tag"].sum()),
            "tunnel_tag_edges": int(edges["has_tunnel_tag"].sum()),
            "intersection_nodes": int(nodes["is_intersection"].sum()),
            "major_intersection_nodes": int(nodes["is_major_intersection"].sum()),
        },
        "imputation_rules": {
            "speed": {
                "motorway": 100.0,
                "trunk": 80.0,
                "primary": 50.0,
                "secondary": 50.0,
                "tertiary": 40.0,
                "living_street": 15.0,
                "residential": 30.0,
                "unclassified": 30.0,
                "default": 30.0,
            },
            "lanes": {
                "motorway": 2,
                "trunk": 2,
                "primary": 2,
                "secondary": 1,
                "tertiary": 1,
                "default": 1,
            },
            "capacity_veh_per_hour_per_lane": {
                "motorway": 1800,
                "trunk_or_primary": 1400,
                "secondary": 1200,
                "tertiary": 1000,
                "default": 600,
            },
            "service_capacity_rule": "capacity_veh_per_hour / 3600",
            "storage_capacity_rule": "floor(length_m / 7.5) * lanes_est",
        },
        "notes": [
            "core schema is stable for engine work",
            "raw OSM bridge/tunnel/junction tags are retained but not treated as complete ground truth",
            "auxiliary layers remain separate source layers; only key derived flags are fused into core",
        ],
        "file_hashes": {
            "nodes_sha256": file_sha256(core_nodes_path),
            "edges_sha256": file_sha256(core_edges_path),
        },
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_data_dictionary(dict_path)

    # save layers in clean place
    print("[INFO] Saving auxiliary layers...")
    safe_copy(water_path, layers_dir / "water.parquet")
    safe_copy(crossings_path, layers_dir / "road_water_crossings.parquet")
    safe_copy(topo_nodes_path, layers_dir / "topological_nodes.parquet")
    safe_copy(topo_intersections_path, layers_dir / "topological_intersections.parquet")

    # move previews/reports out of processed
    print("[INFO] Moving preview/report files...")
    preview_files = [
        "prototype_network_preview.png",
        "prototype_water_map.png",
        "road_water_crossings_map.png",
        "topological_intersections_map.png",
    ]
    report_files = [
        "canonical_edges_enriched_preview.csv",
        "canonical_edges_enrichment_summary.txt",
        "prototype_water_preview.csv",
        "road_water_crossings_preview.csv",
        "topological_nodes_preview.csv",
        "prototype_area_note.txt",
    ]

    for name in preview_files:
        safe_move(processed_dir / name, previews_dir / name)
    for name in report_files:
        safe_move(processed_dir / name, reports_dir / name)

    # archive deprecated/raw/intermediate clutter
    print("[INFO] Archiving deprecated/intermediate files...")
    deprecated = [
        "maastricht_nodes.parquet",
        "maastricht_edges.parquet",
        "maastricht_network_preview.png",
        "prototype_nodes.parquet",
        "prototype_edges.parquet",
        "prototype_water_raw.parquet",
        "canonical_network_schema_notes.txt",
        "canonical_nodes.parquet",
        "canonical_edges.parquet",
        "prototype_area_v1.geojson",
        "prototype_water_projected.parquet",
        "road_water_crossings.parquet",
        "topological_nodes.parquet",
        "topological_intersections.parquet",
    ]
    for name in deprecated:
        safe_move(processed_dir / name, archive_dir / name)

    # optional leftovers: keep manifest/dictionary out of processed too if present
    extra_processed = [
        "preprocessing_manifest.json",
        "data_dictionary.txt",
    ]
    for name in extra_processed:
        safe_move(processed_dir / name, archive_dir / name)

    print()
    print("[OK] FINAL DATA PACKAGE READY")
    print(f"[OK] Core nodes: {core_nodes_path}")
    print(f"[OK] Core edges: {core_edges_path}")
    print(f"[OK] Core manifest: {manifest_path}")
    print(f"[OK] Core dictionary: {dict_path}")
    print(f"[OK] Layers dir: {layers_dir}")
    print(f"[OK] Previews dir: {previews_dir}")
    print(f"[OK] Reports dir: {reports_dir}")
    print(f"[OK] Archived deprecated files to: {archive_dir}")


if __name__ == "__main__":
    main()