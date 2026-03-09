import pandas as pd
import zipfile
from datetime import datetime
from paths import RAW_DIR, PROCESSED_DIR

TARGET_DATE = "2026-02-20"

STOP_NAME_CONTAINS = "Maastricht, Station"   # zawężamy, żeby nie łapać Randwyck itp.

# okna czasowe (możecie zmienić)
WINDOWS = [
    ("AM_PEAK", "07:00:00", "09:00:00"),
    ("MIDDAY",  "11:00:00", "14:00:00"),
    ("PM_PEAK", "16:00:00", "18:00:00"),
]

def to_seconds(t: str) -> int:
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s

def compute_headway(dep_seconds):
    if len(dep_seconds) < 2:
        return None
    diffs = [dep_seconds[i] - dep_seconds[i-1] for i in range(1, len(dep_seconds))]
    return sum(diffs) / len(diffs) / 60.0

def main():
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

    # Station stop_ids
    station = stops[stops["stop_name"].str.contains(STOP_NAME_CONTAINS, case=False, na=False)].copy()
    station_stop_ids = set(station["stop_id"].unique())
    print("Station stop_ids used:", len(station_stop_ids))

    # active services for date (calendar_dates)
    dt = datetime.strptime(TARGET_DATE, "%Y-%m-%d")
    gtfs_date = dt.strftime("%Y%m%d")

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

    trips_day = trips[trips["service_id"].isin(active_services)].copy()
    trips_day = trips_day.merge(routes[["route_id", "route_short_name", "route_long_name"]], on="route_id", how="left")

    # stop_times at station for active trips
    st = stop_times[stop_times["stop_id"].isin(station_stop_ids)].merge(
        trips_day[["trip_id", "route_short_name", "route_long_name"]],
        on="trip_id",
        how="inner"
    )
    st["dep_s"] = st["departure_time"].apply(to_seconds)

    rows = []
    for label, t0, t1 in WINDOWS:
        s0, s1 = to_seconds(t0), to_seconds(t1)
        w = st[(st["dep_s"] >= s0) & (st["dep_s"] <= s1)].copy()
        for (rsn, rln), g in w.groupby(["route_short_name", "route_long_name"]):
            dep = sorted(g["dep_s"].tolist())
            hw = compute_headway(dep)
            rows.append({
                "route_short_name": rsn,
                "route_long_name": rln,
                "window": label,
                "departures": len(dep),
                "avg_headway_min": None if hw is None else round(hw, 2)
            })

    out = pd.DataFrame(rows)
    out = out.sort_values(["window", "departures"], ascending=[True, False])
    out.to_csv(PROCESSED_DIR / f"arriva_station_headways_{gtfs_date}.csv", index=False)
    print("Saved:", PROCESSED_DIR / f"arriva_station_headways_{gtfs_date}.csv")

if __name__ == "__main__":
    main()