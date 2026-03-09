import pandas as pd
from paths import PROCESSED_DIR

def main():
    routes = pd.read_csv(PROCESSED_DIR / "maastricht_routes.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_trips.csv", low_memory=False)
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_stop_times.csv", low_memory=False)

    # normalize
    for df, cols in [
        (routes, ["route_id", "route_short_name", "agency_name"]),
        (trips, ["trip_id", "route_id", "service_id"]),
        (stop_times, ["trip_id", "stop_id"])
    ]:
        for c in cols:
            if c in df.columns:
                df[c] = df[c].astype(str)

    # Attach route info to trips
    trips_r = trips.merge(
        routes[["route_id", "route_short_name", "route_long_name", "route_type", "agency_name"]],
        on="route_id",
        how="left"
    )

    # 1) trips summary per route
    trips_summary = (
        trips_r.groupby(["route_type", "agency_name", "route_short_name", "route_long_name"])
        .size()
        .reset_index(name="trip_count")
        .sort_values("trip_count", ascending=False)
    )

    # 2) stop_times summary (how many stop events per route) – proxy for “how big”
    st_r = stop_times.merge(trips_r[["trip_id", "route_short_name", "route_type", "agency_name", "service_id"]], on="trip_id", how="left")
    stop_events_summary = (
        st_r.groupby(["route_type", "agency_name", "route_short_name", "service_id"])
        .size()
        .reset_index(name="stop_event_count")
        .sort_values("stop_event_count", ascending=False)
    )

    trips_summary.to_csv(PROCESSED_DIR / "pt_trips_summary.csv", index=False)
    stop_events_summary.to_csv(PROCESSED_DIR / "pt_stop_events_summary.csv", index=False)

    print("Saved:")
    print(" - pt_trips_summary.csv")
    print(" - pt_stop_events_summary.csv")

if __name__ == "__main__":
    main()