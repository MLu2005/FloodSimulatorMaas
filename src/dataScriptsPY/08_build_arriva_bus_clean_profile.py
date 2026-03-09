import pandas as pd
import zipfile
from paths import RAW_DIR, PROCESSED_DIR

DROP_KEYWORDS = ["stopbus", "snelbus", "trein", "ipv trein"]

def has_drop_kw(text: str) -> bool:
    t = ("" if pd.isna(text) else str(text)).lower()
    return any(k in t for k in DROP_KEYWORDS)

def main():
    # Load Maastricht bus-only (already excludes rail if you use these)
    routes = pd.read_csv(PROCESSED_DIR / "maastricht_bus_routes.csv", low_memory=False)
    trips = pd.read_csv(PROCESSED_DIR / "maastricht_bus_trips.csv", low_memory=False)
    stop_times = pd.read_csv(PROCESSED_DIR / "maastricht_bus_stop_times.csv", low_memory=False)

    # Normalize
    routes["route_id"] = routes["route_id"].astype(str)
    routes["route_short_name"] = routes["route_short_name"].astype(str).str.strip()
    routes["route_long_name"] = routes["route_long_name"].astype(str)
    routes["agency_name"] = routes["agency_name"].astype(str)

    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)
    trips["service_id"] = trips["service_id"].astype(str)

    stop_times["trip_id"] = stop_times["trip_id"].astype(str)
    stop_times["stop_id"] = stop_times["stop_id"].astype(str)

    # 1) Filter routes: Arriva only + drop replacement bus types
    routes_clean = routes[routes["agency_name"] == "Arriva"].copy()
    drop_mask = routes_clean["route_short_name"].apply(has_drop_kw) | routes_clean["route_long_name"].apply(has_drop_kw)
    routes_clean = routes_clean[~drop_mask].copy()

    route_ids = set(routes_clean["route_id"].unique())
    trips_clean = trips[trips["route_id"].isin(route_ids)].copy()
    trip_ids = set(trips_clean["trip_id"].unique())
    stop_times_clean = stop_times[stop_times["trip_id"].isin(trip_ids)].copy()

    # Save clean base
    routes_clean.to_csv(PROCESSED_DIR / "maastricht_arriva_bus_routes_clean.csv", index=False)
    trips_clean.to_csv(PROCESSED_DIR / "maastricht_arriva_bus_trips_clean.csv", index=False)
    stop_times_clean.to_csv(PROCESSED_DIR / "maastricht_arriva_bus_stop_times_clean.csv", index=False)

    # 2) Build "frequency proxy" using calendar_dates if present in the GTFS zip
    zf = zipfile.ZipFile(RAW_DIR / "gtfs-nl.zip", "r")
    if "calendar_dates.txt" not in zf.namelist():
        print("No calendar_dates.txt in GTFS zip - cannot compute frequency proxy.")
        return

    with zf.open("calendar_dates.txt") as f:
        cald = pd.read_csv(f, low_memory=False)

    cald["service_id"] = cald["service_id"].astype(str)
    # date is YYYYMMDD, exception_type: 1=added, 2=removed
    cald["date"] = cald["date"].astype(str)
    cald["exception_type"] = pd.to_numeric(cald["exception_type"], errors="coerce")

    # Keep only "added service" dates
    cald_added = cald[cald["exception_type"] == 1].copy()

    # Join trips -> calendar_dates to know on which dates each trip runs (as proxy)
    trips_dates = trips_clean.merge(cald_added[["service_id", "date"]], on="service_id", how="inner")

    # Summary per route_short_name:
    # - unique dates covered
    # - number of trips across all those dates
    # - trips per date (avg)
    trips_dates = trips_dates.merge(
        routes_clean[["route_id", "route_short_name", "route_long_name"]],
        on="route_id", how="left"
    )

    summary = trips_dates.groupby(["route_short_name", "route_long_name"]).agg(
        unique_dates=("date", "nunique"),
        trips_total=("trip_id", "nunique")
    ).reset_index()

    summary["avg_trips_per_date"] = summary["trips_total"] / summary["unique_dates"]
    summary = summary.sort_values("avg_trips_per_date", ascending=False)

    summary.to_csv(PROCESSED_DIR / "maastricht_arriva_bus_frequency_proxy.csv", index=False)

    print("Saved clean Arriva bus dataset + frequency proxy:")
    print(" routes_clean:", len(routes_clean), "unique short names:", routes_clean["route_short_name"].nunique())
    print(" trips_clean:", len(trips_clean))
    print(" stop_times_clean:", len(stop_times_clean))
    print(" frequency proxy rows:", len(summary))

if __name__ == "__main__":
    main()