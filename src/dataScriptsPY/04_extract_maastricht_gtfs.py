import pandas as pd
import zipfile
from pathlib import Path

from paths import RAW_DIR, PROCESSED_DIR


def read_gtfs_table(zf: zipfile.ZipFile, name: str) -> pd.DataFrame:
    with zf.open(name) as f:
        # low_memory=False -> mniej ostrzeżeń o mixed types
        return pd.read_csv(f, low_memory=False)


def main():
    # 1) Load Maastricht stops list (already mapped to nearest nodes)
    stops_path = PROCESSED_DIR / "maastricht_stops_mapped.csv"
    if not stops_path.exists():
        raise FileNotFoundError(f"Missing file: {stops_path}. Run 03_extract_and_map_stops.py first.")

    stops_m = pd.read_csv(stops_path, low_memory=False)
    maastricht_stop_ids = set(stops_m["stop_id"].astype(str))

    # 2) Open GTFS zip
    gtfs_zip_path = RAW_DIR / "gtfs-nl.zip"
    if not gtfs_zip_path.exists():
        raise FileNotFoundError(f"Missing file: {gtfs_zip_path}. Run 02_download_gtfs_nl.py first.")

    gtfs_zip = zipfile.ZipFile(gtfs_zip_path, "r")
    files = set(gtfs_zip.namelist())

    # 3) Read required tables
    stop_times = read_gtfs_table(gtfs_zip, "stop_times.txt")
    trips = read_gtfs_table(gtfs_zip, "trips.txt")
    routes = read_gtfs_table(gtfs_zip, "routes.txt")

    agency = None
    if "agency.txt" in files:
        agency = read_gtfs_table(gtfs_zip, "agency.txt")

    # Ensure IDs are strings (GTFS often mixes numeric + string ids)
    stop_times["stop_id"] = stop_times["stop_id"].astype(str)
    stop_times["trip_id"] = stop_times["trip_id"].astype(str)

    trips["trip_id"] = trips["trip_id"].astype(str)
    trips["route_id"] = trips["route_id"].astype(str)

    routes["route_id"] = routes["route_id"].astype(str)

    # 4) Filter stop_times to those that visit Maastricht stops
    st_m = stop_times[stop_times["stop_id"].isin(maastricht_stop_ids)].copy()

    # 5) Trips that stop in Maastricht
    trip_ids = set(st_m["trip_id"].unique())
    trips_m = trips[trips["trip_id"].isin(trip_ids)].copy()

    # 6) Routes used by those trips
    route_ids = set(trips_m["route_id"].unique())
    routes_m = routes[routes["route_id"].isin(route_ids)].copy()

    # Optional: attach agency_name if available
    if agency is not None and "agency_id" in routes_m.columns and "agency_id" in agency.columns:
        agency["agency_id"] = agency["agency_id"].astype(str)
        routes_m["agency_id"] = routes_m["agency_id"].astype(str)
        if "agency_name" in agency.columns:
            routes_m = routes_m.merge(agency[["agency_id", "agency_name"]], on="agency_id", how="left")

    # 7) Save outputs
    st_out = PROCESSED_DIR / "maastricht_stop_times.csv"
    trips_out = PROCESSED_DIR / "maastricht_trips.csv"
    routes_out = PROCESSED_DIR / "maastricht_routes.csv"

    st_m.to_csv(st_out, index=False)
    trips_m.to_csv(trips_out, index=False)
    routes_m.to_csv(routes_out, index=False)

    print("Saved:")
    print(f" - {st_out} rows={len(st_m)}")
    print(f" - {trips_out} rows={len(trips_m)}")
    print(f" - {routes_out} rows={len(routes_m)}")


if __name__ == "__main__":
    main()