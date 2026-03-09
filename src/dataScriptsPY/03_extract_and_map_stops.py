import pandas as pd
import osmnx as ox
from pathlib import Path
import zipfile

# Przybliżony bounding box Maastricht (możesz potem doprecyzować)
# north, south, east, west
MAA_BBOX = (50.88, 50.82, 5.73, 5.66)

def read_gtfs_table(zf: zipfile.ZipFile, name: str) -> pd.DataFrame:
    with zf.open(name) as f:
        return pd.read_csv(f)

def main():
    # 1) Load road graph
    G = ox.load_graphml("../data/processed/map/maastricht_drive.graphml")
    nodes_gdf, _ = ox.graph_to_gdfs(G)

    # 2) Open GTFS zip
    gtfs_zip = zipfile.ZipFile("../data/raw/gtfs-nl.zip", "r")

    stops = read_gtfs_table(gtfs_zip, "stops.txt")

    # 3) Filter stops to Maastricht bbox
    north, south, east, west = MAA_BBOX
    stops_m = stops[
        (stops["stop_lat"] <= north) &
        (stops["stop_lat"] >= south) &
        (stops["stop_lon"] <= east) &
        (stops["stop_lon"] >= west)
        ].copy()

    # 4) Map each stop to nearest graph node (OSMnx does this nicely)
    nearest_nodes = ox.distance.nearest_nodes(
        G,
        X=stops_m["stop_lon"].to_list(),
        Y=stops_m["stop_lat"].to_list()
    )
    stops_m["nearest_node"] = nearest_nodes

    # 5) Save baseline stops
    Path("../data/processed").mkdir(parents=True, exist_ok=True)
    stops_m.to_csv("data/processed/maastricht_stops_mapped.csv", index=False)

    print("Stops in Maastricht bbox:", len(stops_m))
    print("Saved data/processed/maastricht_stops_mapped.csv")

if __name__ == "__main__":
    main()