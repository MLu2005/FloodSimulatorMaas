import json
import hashlib
import pandas as pd
import pydeck as pdk
import streamlit as st

from paths import MAP_DIR, ANALYSIS_DIR, GTFS_DERIVED_DIR, GTFS_RAW_DIR

DATE_TAG = "20260220"  # dopasuj do stop_departures_windows_YYYYMMDD.csv


# ----------------------------
# Helpers
# ----------------------------
def stable_color(name: str) -> list:
    """Deterministic color [r,g,b] based on a string."""
    h = hashlib.md5(name.encode("utf-8")).hexdigest()
    r = int(h[0:2], 16)
    g = int(h[2:4], 16)
    b = int(h[4:6], 16)
    # brighten a bit so colors are visible on dark background
    r = 80 + (r % 176)
    g = 80 + (g % 176)
    b = 80 + (b % 176)
    return [r, g, b]


def stop_color(deps: float) -> list:
    """Color stops by activity in selected window."""
    if deps <= 0:
        return [120, 120, 120]
    if deps <= 3:
        return [90, 170, 255]
    if deps <= 10:
        return [30, 144, 255]
    return [0, 95, 210]


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# ----------------------------
# Streamlit UI
# ----------------------------
st.set_page_config(layout="wide")
st.title("Maastricht 3D – Buildings + Stops + Routes (Layered)")

# Files
buildings_path = MAP_DIR / "maastricht_buildings.geojson"
stops_membership_path = ANALYSIS_DIR / "stop_route_membership_per_stop.csv"
deps_path = ANALYSIS_DIR / f"stop_departures_windows_{DATE_TAG}.csv"
master_stops_path = GTFS_DERIVED_DIR / "maastricht_bus_route_master_stops.csv"
stops_raw_path = GTFS_RAW_DIR / "maastricht_stops_mapped.csv"

missing = []
for p in [buildings_path, stops_membership_path, deps_path, master_stops_path, stops_raw_path]:
    if not p.exists():
        missing.append(str(p))

if missing:
    st.error("Missing required files:\n" + "\n".join(missing))
    st.stop()

# Load data
buildings_geojson = load_json(buildings_path)

stops_per_stop = pd.read_csv(stops_membership_path, low_memory=False)
deps = pd.read_csv(deps_path, low_memory=False)
master_stops = pd.read_csv(master_stops_path, low_memory=False)
stops_raw = pd.read_csv(stops_raw_path, low_memory=False)

# Normalize
stops_per_stop["stop_id"] = stops_per_stop["stop_id"].astype(str)
deps["stop_id"] = deps["stop_id"].astype(str)
deps["route_short_name"] = deps["route_short_name"].astype(str).str.strip()
deps["window"] = deps["window"].astype(str)

master_stops["stop_id"] = master_stops["stop_id"].astype(str)
master_stops["route_id"] = master_stops["route_id"].astype(str)
if "stop_sequence" in master_stops.columns:
    master_stops["stop_sequence"] = pd.to_numeric(master_stops["stop_sequence"], errors="coerce")

stops_raw["stop_id"] = stops_raw["stop_id"].astype(str)

# UI controls
windows = sorted(deps["window"].unique().tolist())
window = st.selectbox("Time window", windows, index=0)

all_routes = sorted(deps["route_short_name"].unique().tolist(), key=lambda x: (len(x), x))
route_filter = st.selectbox("Route filter (route_short_name)", ["ALL"] + all_routes, index=0)

show_all_routes_lines = st.checkbox(
    "Draw route lines for ALL visible routes (can be heavy). If off, draw only filtered route.",
    value=False
)

# Map style option (may need Mapbox token, so keep optional)
use_basemap = st.checkbox("Use basemap tiles (Mapbox dark style, may require token)", value=False)

# ----------------------------
# Prepare stops layer (filtering)
# ----------------------------
d = deps[deps["window"] == window].copy()
if route_filter != "ALL":
    d = d[d["route_short_name"] == route_filter]

dep_stop = d.groupby("stop_id")["departures"].sum().reset_index(name="departures_window")

stops_merged = stops_per_stop.merge(dep_stop, on="stop_id", how="left")
stops_merged["departures_window"] = stops_merged["departures_window"].fillna(0)

# IMPORTANT: When a route is selected, keep only stops that have departures in this window
if route_filter != "ALL":
    stops_merged = stops_merged[stops_merged["departures_window"] > 0].copy()

stops_merged["window"] = window
stops_merged["stop_color"] = stops_merged["departures_window"].apply(stop_color)

# Make stop dots smaller and clearer
# radius in meters-ish depending on zoom
stops_merged["stop_radius"] = (10 + stops_merged["departures_window"] * 1.2).clip(upper=60)

# ----------------------------
# Prepare route lines (PathLayer)
# ----------------------------
# We need: route_short_name -> ordered stop_id list -> coordinates list

# Build mapping stop_id -> (lon, lat)
stop_xy = stops_raw.set_index("stop_id")[["stop_lon", "stop_lat"]].to_dict("index")

# We don't have route_id <-> route_short_name here.
# We'll derive which route_short_name we want from departures file, then build paths
# using stop order from master_stops:
# BUT master_stops is keyed by route_id, not route_short_name.
# So: we need route_id for a given route_short_name.
#
# Easiest: get route_id list from departures file doesn't have route_id.
# So we use membership file? It also doesn't have route_id.
# Therefore: we will build route paths using an approximation:
# - For each route_short_name, take all stops that appear with this route_short_name in deps for the date,
# - Order them by nearest master pattern route_id that shares most stops (best-effort),
# - If no match, order by latitude/longitude (fallback).
#
# This gives a visually correct-ish line for demo; later we can bind route_id properly.
#
# If you want perfect ordering, we can add route_id to stop_departures_windows generation.

# Load long membership to know stop list per route_short_name
membership_long_path = ANALYSIS_DIR / "stop_route_membership_long.csv"
if membership_long_path.exists():
    membership_long = pd.read_csv(membership_long_path, low_memory=False)
    membership_long["stop_id"] = membership_long["stop_id"].astype(str)
    membership_long["route_short_name"] = membership_long["route_short_name"].astype(str).str.strip()
else:
    membership_long = None

def build_path_for_route_short_name(rsn: str):
    # Get stops served by this route (from membership if available, else from deps)
    if membership_long is not None:
        stop_ids = membership_long[membership_long["route_short_name"] == rsn]["stop_id"].dropna().astype(str).unique().tolist()
    else:
        stop_ids = d[d["route_short_name"] == rsn]["stop_id"].dropna().astype(str).unique().tolist()

    stop_ids_set = set(stop_ids)

    # Try to find a master route_id pattern that overlaps most with these stops
    best_route_id = None
    best_overlap = 0

    # This can be a bit heavy but number of route_ids is limited; still ok for Maastricht
    for rid, grp in master_stops.groupby("route_id"):
        ms = grp["stop_id"].astype(str).tolist()
        overlap = len(stop_ids_set.intersection(ms))
        if overlap > best_overlap:
            best_overlap = overlap
            best_route_id = rid

    ordered_stop_ids = None

    if best_route_id is not None and best_overlap >= 5:
        # order by master stop_sequence, then keep only stops that belong to this route_short_name set
        grp = master_stops[master_stops["route_id"] == best_route_id].copy()
        grp = grp.sort_values("stop_sequence")
        ordered_stop_ids = [sid for sid in grp["stop_id"].astype(str).tolist() if sid in stop_ids_set]
    else:
        # fallback ordering: by lon/lat (not perfect but gives something)
        pts = []
        for sid in stop_ids:
            xy = stop_xy.get(sid)
            if xy:
                pts.append((sid, xy["stop_lon"], xy["stop_lat"]))
        pts.sort(key=lambda x: (x[2], x[1]))  # lat then lon
        ordered_stop_ids = [p[0] for p in pts]

    # build path coords
    path = []
    for sid in ordered_stop_ids:
        xy = stop_xy.get(sid)
        if xy:
            path.append([float(xy["stop_lon"]), float(xy["stop_lat"])])

    # keep only meaningful paths
    if len(path) < 2:
        return None
    return path


# Decide which routes to draw as lines
routes_to_draw = []
if route_filter != "ALL" and not show_all_routes_lines:
    routes_to_draw = [route_filter]
else:
    # draw only routes that actually have departures in this window (to avoid clutter)
    routes_to_draw = sorted(d["route_short_name"].unique().tolist(), key=lambda x: (len(x), x))

# Build path layer data
route_line_rows = []
for rsn in routes_to_draw:
    path = build_path_for_route_short_name(rsn)
    if path is None:
        continue
    route_line_rows.append({
        "route_short_name": rsn,
        "path": path,
        "color": stable_color(rsn),
    })

# ----------------------------
# View + Layers
# ----------------------------
view_state = pdk.ViewState(
    latitude=50.851,
    longitude=5.690,
    zoom=12,
    pitch=70,
    bearing=20,
)

# Buildings
buildings_layer = pdk.Layer(
    "GeoJsonLayer",
    data=buildings_geojson,
    opacity=0.30,
    stroked=False,
    filled=True,
    extruded=True,
    wireframe=False,
    get_elevation="properties.height_m",
    elevation_scale=5,  # increase if you want even taller
    get_fill_color=[190, 190, 190],
    pickable=True,
)

# Route lines (Layer #3, above stops)
route_layer = pdk.Layer(
    "PathLayer",
    data=route_line_rows,
    get_path="path",
    get_color="color",
    width_min_pixels=2,
    get_width=6,
    pickable=True,
    # route layer above buildings & stops
    get_elevation=80,
)

# Stops (Layer #2)
stops_layer = pdk.Layer(
    "ScatterplotLayer",
    data=stops_merged,
    get_position=["stop_lon", "stop_lat"],
    get_radius="stop_radius",
    get_fill_color="stop_color",
    opacity=0.85,
    pickable=True,
    stroked=True,
    get_line_color=[255, 255, 255],
    line_width_min_pixels=1,
    get_elevation=50,
)

tooltip = {
    "html": """
    <b>{stop_name}</b><br/>
    routes: {routes_here}<br/>
    departures ({window}): {departures_window}<br/>
    nearest_node: {nearest_node}
    """,
    "style": {"backgroundColor": "white", "color": "black"},
}

map_style = None
if use_basemap:
    map_style = "mapbox://styles/mapbox/dark-v11"

deck = pdk.Deck(
    layers=[buildings_layer, route_layer, stops_layer],
    initial_view_state=view_state,
    map_style=map_style,
    tooltip=tooltip,
)

st.pydeck_chart(deck)

# ----------------------------
# Sidebar debug + legend
# ----------------------------
with st.sidebar:
    st.subheader("Debug")
    st.write("Buildings file:", str(buildings_path))
    # show sample props that has height if possible
    sample_props = None
    for feat in buildings_geojson.get("features", []):
        props = feat.get("properties", {})
        if props.get("height_m") is not None:
            sample_props = props
            break
    if sample_props is None and buildings_geojson.get("features"):
        sample_props = buildings_geojson["features"][0].get("properties", {})
    st.write("Sample building properties:", sample_props)

    st.write("Stops rows:", len(stops_merged))
    st.write("Departures rows (filtered):", len(d))
    st.write("Route filter:", route_filter)
    st.write("Window:", window)
    st.write("Route lines drawn:", len(route_line_rows))

    st.subheader("Route colors")
    # show a mini legend
    for rr in route_line_rows[:25]:
        st.markdown(f"- **{rr['route_short_name']}**  color={rr['color']}")
    if len(route_line_rows) > 25:
        st.caption("Legend truncated to first 25 routes.")