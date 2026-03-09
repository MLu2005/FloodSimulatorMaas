import osmnx as ox

G = ox.load_graphml("../data/processed/map/maastricht_drive.graphml")
fig, ax = ox.plot_graph(G, node_size=0, edge_linewidth=0.8, show=False, close=False)
fig.savefig("data/processed/maastricht_drive_preview.png", dpi=200)
print("Saved preview image: data/processed/maastricht_drive_preview.png")