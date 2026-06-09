# Co-authored-by: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from flood_evac.elevation.ahn4.augment import GraphData


# writer: Omar
def make_source_validation_plot(
    graph: GraphData,
    nodes_aug: pd.DataFrame,
    out_png: Path,
) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    nodes = gpd.GeoDataFrame(
        nodes_aug[["node_id", "z", "z_source"]].copy(),
        geometry=graph.nodes_28992.geometry,
        crs="EPSG:28992",
    )
    fig, ax = plt.subplots(figsize=(12, 10))
    graph.edges_28992.plot(ax=ax, color="#444444", linewidth=0.2, alpha=0.2)

    ahn = nodes[nodes["z_source"] == "ahn"]
    bel = nodes[nodes["z_source"] == "belgium"]
    miss = nodes[nodes["z"].isna()]

    if len(ahn):
        ahn.plot(ax=ax, color="#1f77b4", markersize=4, alpha=0.8, label=f"AHN nodes ({len(ahn)})")
    if len(bel):
        bel.plot(ax=ax, color="#2ca02c", markersize=4, alpha=0.8, label=f"Belgium nodes ({len(bel)})")
    if len(miss):
        miss.plot(ax=ax, color="#d62728", markersize=6, alpha=0.9, label=f"Missing nodes ({len(miss)})")

    ax.set_title("Merged Terrain Source Coverage (AHN vs Belgium vs Missing)")
    ax.set_axis_off()
    ax.legend(loc="upper right")
    fig.savefig(out_png, dpi=220, bbox_inches="tight")
    plt.close(fig)

