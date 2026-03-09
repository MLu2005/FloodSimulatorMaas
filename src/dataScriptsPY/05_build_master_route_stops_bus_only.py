import pandas as pd
from paths import PROCESSED_DIR

def main():
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_bus_stop_times.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_bus_trips.csv", low_memory=False)

    stop_times["trip_id"] = stop_times["trip_id"].astype(str)
    stop_times["stop_id"] = stop_times["stop_id"].astype(str)
    if "stop_sequence" in stop_times.columns:
        stop_times["stop_sequence"] = pd.to_numeric(stop_times["stop_sequence"], errors="coerce")

    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)

    st = stop_times.merge(trips[["trip_id", "route_id"]], on="trip_id", how="left").dropna(subset=["route_id"])
    st = st.sort_values(["trip_id", "stop_sequence"])

    trip_patterns = (
        st.groupby(["route_id", "trip_id"])["stop_id"]
        .apply(lambda s: tuple(s.tolist()))
        .reset_index(name="stop_pattern")
    )

    patterns = (
        trip_patterns.groupby(["route_id", "stop_pattern"])
        .size()
        .reset_index(name="count")
        .sort_values(["route_id", "count"], ascending=[True, False])
    )

    master = patterns.groupby("route_id").head(1).copy()
    master = master.rename(columns={"stop_pattern": "master_stop_pattern", "count": "master_count"})

    master_long_rows = []
    for _, row in master.iterrows():
        route_id = row["route_id"]
        pattern = row["master_stop_pattern"]
        for idx, stop_id in enumerate(pattern, start=1):
            master_long_rows.append({"route_id": route_id, "stop_sequence": idx, "stop_id": stop_id})

    master_long = pd.DataFrame(master_long_rows)

    patterns.to_csv(PROCESSED_DIR / "maastricht_bus_route_stop_patterns.csv", index=False)
    master.to_csv(PROCESSED_DIR / "maastricht_bus_route_master_patterns.csv", index=False)
    master_long.to_csv(PROCESSED_DIR / "maastricht_bus_route_master_stops.csv", index=False)

    print("Saved bus-only master lists.")
    print("Bus routes:", master["route_id"].nunique())

if __name__ == "__main__":
    main()