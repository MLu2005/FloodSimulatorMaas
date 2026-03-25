from pathlib import Path
import hashlib
import json
import pandas as pd


POLYGON_COORDS = [
    (5.620, 50.888),
    (5.640, 50.894),
    (5.684, 50.892),
    (5.724, 50.882),
    (5.737, 50.846),
    (5.735, 50.812),
    (5.720, 50.795),
    (5.704, 50.789),
    (5.688, 50.793),
    (5.670, 50.801),
    (5.648, 50.812),
    (5.632, 50.832),
    (5.620, 50.850),
    (5.620, 50.888),
]


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"

    canonical_nodes_path = processed_dir / "canonical_nodes.parquet"
    canonical_edges_path = processed_dir / "canonical_edges.parquet"
    water_path = processed_dir / "prototype_water_projected.parquet"
    crossings_path = processed_dir / "road_water_crossings.parquet"
    topo_path = processed_dir / "topological_intersections.parquet"
    polygon_path = processed_dir / "prototype_area_v1.geojson"

    nodes = pd.read_parquet(canonical_nodes_path)
    edges = pd.read_parquet(canonical_edges_path)

    manifest = {
        "dataset_name": "maastricht_prototype_v1",
        "description": "Prototype evacuation preprocessing package for Maastricht custom study area",
        "coordinate_reference_system": "EPSG:32631",
        "source": {
            "road_network": "OpenStreetMap via OSMnx",
            "water_features": "OpenStreetMap via OSMnx features",
        },
        "study_area": {
            "type": "custom polygon",
            "polygon_coords_lon_lat": POLYGON_COORDS,
            "polygon_file": str(polygon_path.name),
        },
        "network_summary": {
            "node_count": int(len(nodes)),
            "edge_count": int(len(edges)),
        },
        "canonical_contract": {
            "node_file": canonical_nodes_path.name,
            "edge_file": canonical_edges_path.name,
        },
        "auxiliary_layers": {
            "water_file": water_path.name if water_path.exists() else None,
            "crossings_file": crossings_path.name if crossings_path.exists() else None,
            "topological_intersections_file": topo_path.name if topo_path.exists() else None,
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
            "storage_capacity_rule": "floor(length_m / 7.5) * lanes_est",
            "service_capacity_rule": "capacity_veh_per_hour / 3600",
        },
        "notes": [
            "bridge/tunnel/junction raw OSM tags are retained but not treated as complete ground truth",
            "water crossings and topological intersections are stored as separate auxiliary layers",
            "AHN/elevation should be added later as a separate overlay layer, not embedded into canonical graph core",
        ],
        "file_hashes": {
            "canonical_nodes_sha256": file_sha256(canonical_nodes_path),
            "canonical_edges_sha256": file_sha256(canonical_edges_path),
        },
    }

    out_path = processed_dir / "preprocessing_manifest.json"
    out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[OK] Saved manifest to: {out_path}")


if __name__ == "__main__":
    main()