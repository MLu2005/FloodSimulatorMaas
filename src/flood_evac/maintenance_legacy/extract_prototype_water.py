from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import osmnx as ox
import pandas as pd
from shapely.geometry import Polygon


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


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    ox.settings.http_user_agent = "flood-evac-prototype/1.0"
    ox.settings.use_cache = True
    ox.settings.log_console = True

    polygon = Polygon(POLYGON_COORDS)
    if not polygon.is_valid:
        raise RuntimeError("Polygon is invalid")

    print("[INFO] Loading canonical graph data...")
    nodes = pd.read_parquet(processed_dir / "canonical_nodes.parquet")

    print("[INFO] Downloading focused water features...")
    tags = {
        "waterway": ["river", "canal"],
        "natural": ["water"],
    }

    water_gdf = ox.features_from_polygon(polygon, tags)

    if water_gdf.empty:
        raise RuntimeError("No water features returned from OSM")

    print(f"[INFO] Raw water features: {len(water_gdf)}")

    # keep only useful geometry types
    water_gdf = water_gdf[
        water_gdf.geometry.geom_type.isin(
            ["LineString", "MultiLineString", "Polygon", "MultiPolygon"]
        )
    ].copy()

    print(f"[INFO] After geometry filter: {len(water_gdf)}")

    # keep only useful columns if present
    keep_cols = [c for c in ["waterway", "natural", "name", "geometry"] if c in water_gdf.columns]
    water_gdf = water_gdf[keep_cols].copy()

    # project to graph CRS
    water_gdf = water_gdf.to_crs("EPSG:32631")

    # optional spatial clip to graph extent + small padding
    min_x, max_x = nodes["x"].min(), nodes["x"].max()
    min_y, max_y = nodes["y"].min(), nodes["y"].max()
    pad = 1500

    bbox = Polygon([
        (min_x - pad, min_y - pad),
        (max_x + pad, min_y - pad),
        (max_x + pad, max_y + pad),
        (min_x - pad, max_y + pad),
        (min_x - pad, min_y - pad),
    ])
    bbox_gdf = gpd.GeoDataFrame({"name": ["bbox"]}, geometry=[bbox], crs="EPSG:32631")

    water_gdf = gpd.clip(water_gdf, bbox_gdf)
    print(f"[INFO] After bbox clip: {len(water_gdf)}")

    raw_path = processed_dir / "prototype_water_projected.parquet"
    water_gdf.to_parquet(raw_path)
    print(f"[OK] Saved projected water features to: {raw_path}")

    preview_path = processed_dir / "prototype_water_preview.csv"
    water_gdf.drop(columns="geometry").head(50).to_csv(preview_path, index=False)
    print(f"[OK] Saved preview CSV to: {preview_path}")

    fig, ax = plt.subplots(figsize=(12, 12))

    ax.scatter(nodes["x"], nodes["y"], s=1, alpha=0.05, label="road nodes")

    line_like = water_gdf[water_gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    poly_like = water_gdf[water_gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]

    if not poly_like.empty:
        poly_like.plot(ax=ax, alpha=0.35)
    if not line_like.empty:
        line_like.plot(ax=ax, linewidth=1.5)

    ax.set_title("Prototype area: focused water features")
    ax.set_xlabel("x")
    ax.set_ylabel("y")

    out_plot = processed_dir / "prototype_water_map.png"
    fig.savefig(out_plot, dpi=220, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Saved water map to: {out_plot}")


if __name__ == "__main__":
    main()