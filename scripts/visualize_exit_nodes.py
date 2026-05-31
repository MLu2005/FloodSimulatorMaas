# Written by Kristupas
import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd
from matplotlib.collections import LineCollection


ox.settings.use_cache = False

EXIT_NODES = [
    34568791,
    1374488014,
    41938392,
    41932907,
    41932798,
    41970542,
    432432704,
    41979016,
    41979162,
    42003549,
    42005643,

    # possibly bad ones:
    8423031428,
    865346647,
    41937031,
    42022557,
    30975745,
    30985236,
    31505597,
]


nodes = pd.read_parquet("data/core/nodes.parquet", columns=["node_id", "x", "y"])
edges = pd.read_parquet("data/core/edges.parquet", columns=["u", "v"])
maastricht = ox.geocode_to_gdf("Maastricht, Limburg, Netherlands").to_crs("EPSG:32631")

positions = nodes.set_index("node_id")[["x", "y"]]
edge_segments = [
    [
        positions.loc[edge.u, ["x", "y"]].to_numpy(),
        positions.loc[edge.v, ["x", "y"]].to_numpy(),
    ]
    for edge in edges.itertuples(index=False)
]

_, ax = plt.subplots(figsize=(12, 10))
ax.add_collection(LineCollection(edge_segments, colors="#000000", linewidths=0.45, alpha=0.5))
maastricht.boundary.plot(ax=ax, color="#0066ff", linewidth=2, zorder=2)
ax.scatter(nodes["x"], nodes["y"], s=4, c="#000000", alpha=0.5)

exit_nodes = nodes[nodes["node_id"].isin(EXIT_NODES)]
ax.scatter(exit_nodes["x"], exit_nodes["y"], s=80, c="#ff0000", zorder=3)

for row in exit_nodes.itertuples(index=False):
    ax.annotate(
        str(row.node_id),
        xy=(row.x, row.y),
        xytext=(6, 6),
        textcoords="offset points",
        fontsize=9,
        color="#ff0000",
        weight="bold",
        zorder=4,
        clip_on=False,
    )

ax.set_title("Exit nodes")
ax.set_aspect("equal", adjustable="datalim")
ax.autoscale()
plt.show()
