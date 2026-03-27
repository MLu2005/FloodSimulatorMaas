from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"

    text = """
DATA DICTIONARY — MAASTRICHT PROTOTYPE V1

1. canonical_nodes.parquet
Core node table used by the simulation engine.

Columns:
- node_id: stable node identifier from projected canonical graph
- x: projected x coordinate (EPSG:32631)
- y: projected y coordinate (EPSG:32631)
- street_count: number of incident undirected street segments at node
- geometry: node point geometry

2. canonical_edges.parquet
Core edge table used by the simulation engine.

Columns:
- edge_id: stable edge identifier for this canonical export
- u: start node id
- v: end node id
- key: OSMnx multigraph edge key
- osmid: original OSM way id(s), sometimes list-like
- highway: OSM road class
- name: road name if available
- oneway: whether edge is one-way
- reversed: OSMnx reverse metadata if present
- length: edge length in meters
- maxspeed: raw OSM maxspeed tag
- speed_kph: final speed used in preprocessing
- imputed_speed_flag: True if speed_kph was imputed heuristically
- lanes: raw OSM lane tag
- lanes_est: final lane count used in preprocessing
- imputed_lanes_flag: True if lanes_est was imputed heuristically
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

3. prototype_water_projected.parquet
Auxiliary water layer, not core simulation graph.

Typical columns:
- waterway: OSM waterway tag
- natural: OSM natural tag
- name: water feature name
- geometry: projected geometry in EPSG:32631

4. road_water_crossings.parquet
Auxiliary candidate crossing layer.
Road edges intersecting water features.

Typical columns:
- edge_id
- u
- v
- osmid
- name
- highway
- geometry
- plus inherited edge attributes

5. topological_intersections.parquet
Auxiliary topological decision-point layer derived from graph structure.

Typical columns:
- node_id
- x
- y
- street_count
- undirected_degree
- in_degree
- out_degree
- total_degree
- node_class

NODE CLASS MEANING
- endpoint: leaf / dead-end type node
- connector: simple pass-through node
- intersection: branching node
- major_intersection: strongly branching node

IMPORTANT NOTES
- canonical_nodes.parquet and canonical_edges.parquet are the stable core contract for the engine
- water, crossings, topological intersections, and future AHN/elevation are auxiliary overlay layers
- raw OSM bridge/tunnel/junction tags are retained but are not considered complete ground truth
""".strip()

    out_path = processed_dir / "data_dictionary.txt"
    out_path.write_text(text, encoding="utf-8")
    print(f"[OK] Saved data dictionary to: {out_path}")


if __name__ == "__main__":
    main()