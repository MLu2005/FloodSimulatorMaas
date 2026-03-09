import pandas as pd
from paths import PROCESSED_DIR

def main():
    routes = pd.read_csv(PROCESSED_DIR / "maastricht_routes.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_trips.csv", low_memory=False)
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_stop_times.csv", low_memory=False)

    # Ensure string IDs
    routes["route_id"] = routes["route_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)
    trips["trip_id"] = trips["trip_id"].astype(str)
    stop_times["trip_id"] = stop_times["trip_id"].astype(str)

    # Filter: bus only (GTFS route_type 3)
    bus_routes = routes[routes["route_type"] == 3].copy()

    bus_route_ids = set(bus_routes["route_id"].unique())
    bus_trips = trips[trips["route_id"].isin(bus_route_ids)].copy()

    bus_trip_ids = set(bus_trips["trip_id"].unique())
    bus_stop_times = stop_times[stop_times["trip_id"].isin(bus_trip_ids)].copy()

    # Save
    bus_routes.to_csv(PROCESSED_DIR / "maastricht_bus_routes.csv", index=False)
    bus_trips.to_csv(PROCESSED_DIR / "maastricht_bus_trips.csv", index=False)
    bus_stop_times.to_csv(PROCESSED_DIR / "maastricht_bus_stop_times.csv", index=False)

    print("Saved bus-only:")
    print(" - maastricht_bus_routes.csv rows=", len(bus_routes))
    print(" - maastricht_bus_trips.csv rows=", len(bus_trips))
    print(" - maastricht_bus_stop_times.csv rows=", len(bus_stop_times))

if __name__ == "__main__":
    main()