import pandas as pd
import zipfile
from datetime import datetime, time
from paths import RAW_DIR, PROCESSED_DIR

TARGET_DATE = "2026-02-25"         # YYYY-MM-DD
ROUTE_SHORT_NAME = "5"             # np. "5"
TIME_START = "16:00:00"            # okno czasu jak na Google
TIME_END = "19:00:00"

# jak znaleźć właściwy stop: będziemy filtrować po nazwie
STOP_NAME_CONTAINS = "Station"     # możesz doprecyzować np. "Maastricht, Station"

def to_seconds(t: str) -> int:
    # GTFS może mieć godziny > 24:00:00
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s

def main():
    # load cleaned Arriva dataset
    routes = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_routes_clean.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_trips_clean.csv", low_memory=False)
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_arriva_bus_stop_times_clean.csv", low_memory=False)
    stops = pd.read_csv(PROCESSED_DIR / "maastricht_stops_mapped.csv", low_memory=False)

    # normalize
    routes["route_id"] = routes["route_id"].astype(str)
    routes["route_short_name"] = routes["route_short_name"].astype(str).str.strip()
    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)
    trips["service_id"] = trips["service_id"].astype(str)

    stop_times["trip_id"] = stop_times["trip_id"].astype(str)
    stop_times["stop_id"] = stop_times["stop_id"].astype(str)
    stop_times["departure_time"] = stop_times["departure_time"].astype(str)

    stops["stop_id"] = stops["stop_id"].astype(str)
    stops["stop_name"] = stops["stop_name"].astype(str)

    # find stop_ids at Maastricht Station (can be multiple platforms)
    station_stops = stops[stops["stop_name"].str.contains(STOP_NAME_CONTAINS, case=False, na=False)].copy()
    station_stop_ids = set(station_stops["stop_id"].unique())

    print("Station-like stops found:", len(station_stops), "unique stop_ids:", len(station_stop_ids))
    print(station_stops[["stop_id", "stop_name"]].head(15).to_string(index=False))

    # pick route_id for the route_short_name (e.g., "5")
    route_ids = routes[routes["route_short_name"] == ROUTE_SHORT_NAME]["route_id"].unique()
    if len(route_ids) == 0:
        raise RuntimeError(f"No route_id found for route_short_name={ROUTE_SHORT_NAME}")
    route_ids = set(route_ids)

    # parse date
    dt = datetime.strptime(TARGET_DATE, "%Y-%m-%d")
    gtfs_date = dt.strftime("%Y%m%d")

    # load calendar_dates
    zf = zipfile.ZipFile(RAW_DIR / "gtfs-nl.zip", "r")
    with zf.open("calendar_dates.txt") as f:
        cald = pd.read_csv(f, low_memory=False)

    cald["service_id"] = cald["service_id"].astype(str)
    cald["date"] = cald["date"].astype(str)
    cald["exception_type"] = pd.to_numeric(cald["exception_type"], errors="coerce")

    cald_day = cald[cald["date"] == gtfs_date]
    add_services = set(cald_day[cald_day["exception_type"] == 1]["service_id"].unique())
    remove_services = set(cald_day[cald_day["exception_type"] == 2]["service_id"].unique())
    active_services = add_services - remove_services

    # trips active that day for this route
    trips_day = trips[(trips["route_id"].isin(route_ids)) & (trips["service_id"].isin(active_services))].copy()
    trip_ids = set(trips_day["trip_id"].unique())
    print("Trips for route", ROUTE_SHORT_NAME, "active that day:", len(trip_ids))

    # stop_times at station for these trips
    st = stop_times[(stop_times["trip_id"].isin(trip_ids)) & (stop_times["stop_id"].isin(station_stop_ids))].copy()

    # time window
    start_s = to_seconds(TIME_START)
    end_s = to_seconds(TIME_END)

    st["dep_s"] = st["departure_time"].apply(to_seconds)
    st = st[(st["dep_s"] >= start_s) & (st["dep_s"] <= end_s)].sort_values("dep_s")

    # report
    dep_times = st["departure_time"].tolist()
    print("\nDepartures in window:", TIME_START, "-", TIME_END, "count:", len(dep_times))
    print(dep_times[:50])

    # headways
    if len(st) >= 2:
        headways = st["dep_s"].diff().dropna().tolist()
        avg_headway_min = sum(headways) / len(headways) / 60.0
        print("Avg headway in window (min):", round(avg_headway_min, 2))
    else:
        print("Not enough departures to compute headway.")

if __name__ == "__main__":
    main()