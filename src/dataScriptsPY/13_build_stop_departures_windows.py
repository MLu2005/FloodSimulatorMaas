import pandas as pd
import zipfile
from datetime import datetime

from paths import RAW_DIR, GTFS_DERIVED_DIR, GTFS_RAW_DIR, ANALYSIS_DIR

TARGET_DATE = "2026-02-20"  # YYYY-MM-DD

WINDOWS = [
    ("AM_PEAK", "07:00:00", "09:00:00"),
    ("MIDDAY",  "11:00:00", "14:00:00"),
    ("PM_PEAK", "16:00:00", "18:00:00"),
]

def to_seconds(t: str) -> int:
    h, m, s = map(int, t.split(":"))
    return h * 3600 + m * 60 + s

def main():
    routes = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_routes_clean.csv", low_memory=False)
    trips = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_trips_clean.csv", low_memory=False)
    stop_times = pd.read_csv(GTFS_DERIVED_DIR / "maastricht_arriva_bus_stop_times_clean.csv", low_memory=False)
    stops = pd.read_csv(GTFS_RAW_DIR / "maastricht_stops_mapped.csv", low_memory=False)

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

    # Active services for a chosen date using calendar_dates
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

    trips_day = trips[trips["service_id"].isin(active_services)].merge(
        routes[["route_id", "route_short_name", "route_long_name"]],
        on="route_id", how="left"
    )

    st_day = stop_times.merge(
        trips_day[["trip_id", "route_short_name", "route_long_name"]],
        on="trip_id", how="inner"
    )

    st_day["dep_s"] = st_day["departure_time"].apply(to_seconds)

    rows = []
    for label, t0, t1 in WINDOWS:
        s0, s1 = to_seconds(t0), to_seconds(t1)
        w = st_day[(st_day["dep_s"] >= s0) & (st_day["dep_s"] <= s1)].copy()

        # departures count per stop + route
        grp = (
            w.groupby(["stop_id", "route_short_name"])
            .size()
            .reset_index(name="departures")
        )
        grp["window"] = label
        rows.append(grp)

    out = pd.concat(rows, ignore_index=True)

    # Add stop names + coords for UI
    out = out.merge(
        stops[["stop_id", "stop_name", "stop_lat", "stop_lon"]],
        on="stop_id", how="left"
    )

    out_path = ANALYSIS_DIR / f"stop_departures_windows_{gtfs_date}.csv"
    out.to_csv(out_path, index=False)
    print("Saved:", out_path)

if __name__ == "__main__":
    main()