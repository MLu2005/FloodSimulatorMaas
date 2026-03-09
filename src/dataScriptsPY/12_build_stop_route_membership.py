import pandas as pd

from paths import GTFS_DERIVED_DIR, GTFS_RAW_DIR, ANALYSIS_DIR


def main():
    # We'll use the cleaned Arriva bus dataset as "canonical" for bus simulation
    routes = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_routes_clean.csv", low_memory=False)
    trips = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_trips_clean.csv", low_memory=False)
    stop_times = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_stop_times_clean.csv", low_memory=False)
    stops = pd.read_csv(GTFS_RAW_DIR / "maastricht_stops_mapped.csv", low_memory=False)

    # normalize
    routes["route_id"] = routes["route_id"].astype(str)
    routes["route_short_name"] = routes["route_short_name"].astype(str).str.strip()
    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)
    stop_times["trip_id"] = stop_times["trip_id"].astype(str)
    stop_times["stop_id"] = stop_times["stop_id"].astype(str)
    stops["stop_id"] = stops["stop_id"].astype(str)

    # Join: stop_times -> trips -> routes
    st = stop_times[["trip_id", "stop_id"]].merge(
        trips[["trip_id", "route_id"]], on="trip_id", how="left"
    ).merge(
        routes[["route_id", "route_short_name", "route_long_name", "agency_name"]], on="route_id", how="left"
    )

    # Distinct memberships: a stop is served by a route_short_name
    membership = st.dropna(subset=["route_short_name"]).drop_duplicates(
        subset=["stop_id", "route_short_name"]
    )

    # Add stop metadata (name + coordinates)
    membership = membership.merge(
        stops[["stop_id", "stop_name", "stop_lat", "stop_lon", "nearest_node"]],
        on="stop_id", how="left"
    )

    # Create a compact per-stop summary for hover text
    per_stop = (
        membership.groupby(["stop_id", "stop_name", "stop_lat", "stop_lon", "nearest_node"])["route_short_name"]
        .apply(lambda s: ", ".join(sorted(set(s.tolist()), key=lambda x: (len(x), x))))
        .reset_index(name="routes_here")
    )

    # Save:
    membership_out = ANALYSIS_DIR / "stop_route_membership_long.csv"
    perstop_out = ANALYSIS_DIR / "stop_route_membership_per_stop.csv"
    membership.to_csv(membership_out, index=False)
    per_stop.to_csv(perstop_out, index=False)

    print("Saved:")
    print(" -", membership_out)
    print(" -", perstop_out)
    print("Stops:", per_stop["stop_id"].nunique(), "Membership rows:", len(membership))


if __name__ == "__main__":
    main()