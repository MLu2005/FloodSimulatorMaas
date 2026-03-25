from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd


def ensure_geometry(df: pd.DataFrame, crs: str) -> gpd.GeoDataFrame:
    df = df.copy()

    # If geometry is stored as WKB bytes, convert it
    sample = df["geometry"].dropna().iloc[0] if not df["geometry"].dropna().empty else None

    if isinstance(sample, (bytes, bytearray, memoryview)):
        df["geometry"] = gpd.GeoSeries.from_wkb(df["geometry"], crs=crs)
    else:
        df["geometry"] = gpd.GeoSeries(df["geometry"], crs=crs)

    return gpd.GeoDataFrame(df, geometry="geometry", crs=crs)


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    processed_dir = project_root / "data" / "processed"

    edges = pd.read_parquet(core_dir / "edges.parquet")
    water = pd.read_parquet(layers_dir / "water.parquet")

    edges_gdf = ensure_geometry(edges, "EPSG:32631")
    water_gdf = ensure_geometry(water, "EPSG:32631")

    # keep only line/polygon water geometries
    water_gdf = water_gdf[
        water_gdf.geometry.geom_type.isin(
            ["LineString", "MultiLineString", "Polygon", "MultiPolygon"]
        )
    ].copy()

    # spatial join: road edges intersecting water
    crossings = gpd.sjoin(
        edges_gdf,
        water_gdf[["geometry"]],
        how="inner",
        predicate="intersects",
    ).copy()

    # remove duplicate edge matches
    # keep all edge-water relations; only remove exact duplicate rows
    crossings = crossings.drop_duplicates()

    # aggregate crossings per edge
    if "edge_id" not in crossings.columns:
        raise KeyError("Expected 'edge_id' column in road-water crossings output")

    crossings_agg = (
        crossings.groupby("edge_id")
        .size()
        .reset_index(name="crosses_water_count_raw")
    )

    crossings_agg["crosses_water_bool"] = crossings_agg["crosses_water_count_raw"] > 0
    crossings_path = layers_dir / "road_water_crossings.parquet"
    crossings.to_parquet(crossings_path)

    crossings_agg_path = layers_dir / "road_water_crossings_agg.parquet"
    crossings_agg.to_parquet(crossings_agg_path)
    
    preview_cols = [
        c for c in [
            "edge_id", "u", "v", "osmid", "name", "highway",
            "bridge", "tunnel", "length", "maxspeed", "lanes"
        ] if c in crossings.columns
    ]
    preview_csv = processed_dir / "road_water_crossings_preview.csv"
    crossings[preview_cols].to_csv(preview_csv, index=False)

    print(f"[INFO] Candidate road-water crossings: {len(crossings)}")
    print(f"[OK] Saved crossings parquet to: {crossings_path}")
    print(f"[OK] Saved crossings preview to: {preview_csv}")

    # plot
    fig, ax = plt.subplots(figsize=(12, 12))

    # faint road background
    edges_gdf.plot(ax=ax, linewidth=0.4, alpha=0.08)

    # water
    line_like = water_gdf[water_gdf.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    poly_like = water_gdf[water_gdf.geometry.geom_type.isin(["Polygon", "MultiPolygon"])]

    if not poly_like.empty:
        poly_like.plot(ax=ax, alpha=0.35)
    if not line_like.empty:
        line_like.plot(ax=ax, linewidth=1.5)

    # crossings
    crossings.plot(ax=ax, linewidth=2.2)

    ax.set_title("Prototype area: road-water crossing candidates")
    ax.set_xlabel("x")
    ax.set_ylabel("y")

    out_plot = processed_dir / "road_water_crossings_map.png"
    fig.savefig(out_plot, dpi=220, bbox_inches="tight")
    plt.close(fig)

    print(f"[OK] Saved crossings map to: {out_plot}")


if __name__ == "__main__":
    main()