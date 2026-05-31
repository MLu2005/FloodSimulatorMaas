# Written by Kristupas
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.collections import LineCollection
import osmnx as ox

ox.settings.use_cache = False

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

fig, ax = plt.subplots(figsize=(12, 10))

maastricht.boundary.plot(ax=ax, color="#00ff00", linewidth=2, zorder=2)
ax.add_collection(
    LineCollection(
        edge_segments,
        # colors="#8f9699",
        linewidths=0.5,
        alpha=0.5,
        zorder=1,
    )
)
scatter = ax.scatter(
    nodes["x"],
    nodes["y"],
    s=8,
    c="#0000ff",
    edgecolors="none",
    zorder=2,
    picker=True,
)
ax.set_title("Visualize network")
ax.set_aspect("equal", adjustable="datalim")
ax.autoscale()
# ax.margins(0.03)
ax.set_xlabel("x")
ax.set_ylabel("y")

node_ids = nodes["node_id"].astype(str).tolist()
xs = nodes["x"].to_numpy()
ys = nodes["y"].to_numpy()

selected = ax.scatter([], [], facecolors="none", edgecolors="#ff0000", linewidths=2, zorder=4)
annotation = ax.annotate(
    "",
    xy=(0, 0),
    xytext=(10, 10),
    textcoords="offset points",
    # bbox={"boxstyle": "round,pad=0.35", "fc": "white", "ec": "#ff0000", "alpha": 0.95},
    # arrowprops={"arrowstyle": "->", "color": "#ff0000"},
    zorder=5,
)
annotation.set_visible(False)

def show_node(index):
    node_id = node_ids[index]
    x = xs[index]
    y = ys[index]
    annotation.xy = (x, y) # type: ignore
    annotation.set_text(f"{node_id}\n")
    annotation.set_visible(True)
    selected.set_offsets([[x, y]])
    fig.canvas.draw_idle()

def nearest_visible_index(event):
    if event.inaxes != ax:
        return None
    contains, info = scatter.contains(event)
    if not contains:
        return None
    candidates = info.get("ind", [])
    if len(candidates) == 0:
        return None
    mouse = ax.transData.inverted().transform((event.x, event.y))
    return min(
        candidates,
        key=lambda idx: (xs[idx] - mouse[0]) ** 2 + (ys[idx] - mouse[1]) ** 2,
    )

def on_motion(event):
    index = nearest_visible_index(event)
    if index is None:
        return
    show_node(index)

fig.canvas.mpl_connect("motion_notify_event", on_motion)

plt.show()
