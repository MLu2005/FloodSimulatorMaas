import pandas as pd
import zipfile
from datetime import datetime
from paths import RAW_DIR, PROCESSED_DIR

# wybierz dzień roboczy, np. 2026-02-25
TARGET_DATE = "2026-02-20"  # YYYY-MM-DD

def main():
    routes = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_routes_clean.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_trips_clean.csv", low_memory=False)
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_stop_times_clean.csv", low_memory=False)

    # normalize
    routes["route_id"] = routes["route_id"].astype(str)
    routes["route_short_name"] = routes["route_short_name"].astype(str).str.strip()
    routes["route_long_name"] = routes["route_long_name"].astype(str)
    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)
    trips["service_id"] = trips["service_id"].astype(str)
    stop_times["trip_id"] = stop_times["trip_id"].astype(str)

    # parse target date into GTFS format YYYYMMDD
    dt = datetime.strptime(TARGET_DATE, "%Y-%m-%d")
    gtfs_date = dt.strftime("%Y%m%d")

    # read calendar_dates
    zf = zipfile.ZipFile(RAW_DIR / "gtfs-nl.zip", "r")
    with zf.open("calendar_dates.txt") as f:
        cald = pd.read_csv(f, low_memory=False)

    cald["service_id"] = cald["service_id"].astype(str)
    cald["date"] = cald["date"].astype(str)
    cald["exception_type"] = pd.to_numeric(cald["exception_type"], errors="coerce")

    cald_day = cald[cald["date"] == gtfs_date].copy()

    # Active services that day: exception_type=1, remove exception_type=2
    add_services = set(cald_day[cald_day["exception_type"] == 1]["service_id"].unique())
    remove_services = set(cald_day[cald_day["exception_type"] == 2]["service_id"].unique())
    active_services = add_services - remove_services

    # trips active on that day
    trips_day = trips[trips["service_id"].isin(active_services)].copy()

    # Count trips per route (this is "how many departures that day", roughly)
    trips_day = trips_day.merge(routes[["route_id", "route_short_name", "route_long_name"]], on="route_id", how="left")
    summary = (
        trips_day.groupby(["route_short_name", "route_long_name"])
        .size()
        .reset_index(name="trip_count_that_day")
        .sort_values("trip_count_that_day", ascending=False)
    )

    out = PROCESSED_DIR / f"arriva_trips_per_day_{gtfs_date}.csv"
    summary.to_csv(out, index=False)

    print("Active services on", TARGET_DATE, ":", len(active_services))
    print("Trips that day:", len(trips_day))
    print("Saved:", out)

if __name__ == "__main__":
    main()