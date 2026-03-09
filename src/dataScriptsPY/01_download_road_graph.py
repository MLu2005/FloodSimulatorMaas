import osmnx as ox
from pathlib import Path

PLACE = "Maastricht, Netherlands"

def main():
    Path("../data/processed").mkdir(parents=True, exist_ok=True)

    # In OSMnx 2.x this returns a simplified graph by default
    G = ox.graph_from_place(PLACE, network_type="drive")

    ox.save_graphml(G, filepath="../data/processed/map/maastricht_drive.graphml")

    nodes, edges = ox.graph_to_gdfs(G)
    nodes.to_file("data/processed/maastricht_nodes.gpkg", layer="nodes", driver="GPKG")
    edges.to_file("data/processed/maastricht_edges.gpkg", layer="edges", driver="GPKG")

    print("Saved graph + nodes/edges to data/processed/")

if __name__ == "__main__":
    main()