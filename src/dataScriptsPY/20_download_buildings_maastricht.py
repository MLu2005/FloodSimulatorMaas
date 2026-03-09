import osmnx as ox
import pandas as pd
from paths import MAP_DIR

PLACE = "Maastricht, Netherlands"


def parse_height_m(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).lower()
    s = s.replace("meters", "").replace("meter", "").replace("m", "").strip()
    try:
        return float(s)
    except:
        return None


def parse_levels(val):
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(str(val).strip())
    except:
        return None


def main():
    MAP_DIR.mkdir(parents=True, exist_ok=True)

    tags = {"building": True}
    gdf = ox.features_from_place(PLACE, tags=tags)

    # keep only polygons
    gdf = gdf[gdf.geometry.type.isin(["Polygon", "MultiPolygon"])].copy()

    # simplify geometry
    gdf_proj = gdf.to_crs(epsg=3857)
    gdf_proj["geometry"] = gdf_proj["geometry"].simplify(tolerance=2.0, preserve_topology=True)
    gdf = gdf_proj.to_crs(epsg=4326)

    # compute heights
    heights = []
    for _, row in gdf.iterrows():
        h = parse_height_m(row.get("height", None))
        if h is None:
            lv = parse_levels(row.get("building:levels", None))
            if lv is not None:
                h = lv * 3.0
        if h is None:
            h = 10.0
        heights.append(h)

    # FORCE float + no missing
    gdf["height_m"] = pd.Series(heights, dtype="float64")
    gdf["height_m"] = gdf["height_m"].fillna(10.0).clip(lower=6.0)

    # keep minimal columns and reset index
    for col in ["building", "name"]:
        if col not in gdf.columns:
            gdf[col] = None

    gdf_out = gdf[["height_m", "building", "name", "geometry"]].copy().reset_index(drop=True)

    # diagnostics
    null_count = int(gdf_out["height_m"].isna().sum())
    print("height_m nulls:", null_count, "out of", len(gdf_out))
    print("height_m stats:",
          "min=", float(gdf_out["height_m"].min()),
          "median=", float(gdf_out["height_m"].median()),
          "max=", float(gdf_out["height_m"].max()))

    out = MAP_DIR / "maastricht_buildings.geojson"
    gdf_out.to_file(out, driver="GeoJSON")
    print("Saved:", out, "buildings:", len(gdf_out))


if __name__ == "__main__":
    main()