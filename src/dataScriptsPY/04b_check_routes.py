import pandas as pd
from paths import PROCESSED_DIR

routes = pd.read_csv(PROCESSED_DIR / "maastricht_routes.csv", low_memory=False)
trips = pd.read_csv(PROCESSED_DIR / "maastricht_trips.csv", low_memory=False)

# w GTFS najczęściej to pole istnieje:
# routes.txt: route_short_name (np. "1", "2", "350") i route_long_name
# agency_name może być też, jeśli merge z agency się udał
print("routes columns:", routes.columns.tolist())

if "route_short_name" in routes.columns:
    print("\nTop route_short_name counts (routes):")
    print(routes["route_short_name"].value_counts().head(30))

# policz trips per route_id (i dołącz nazwy)
trips["route_id"] = trips["route_id"].astype(str)
routes["route_id"] = routes["route_id"].astype(str)

trips_per_route = trips.groupby("route_id").size().reset_index(name="trip_count")
merged = trips_per_route.merge(routes, on="route_id", how="left").sort_values("trip_count", ascending=False)

print("\nTop routes by trip_count:")
cols = ["route_id", "trip_count"]
for c in ["route_short_name", "route_long_name", "agency_name"]:
    if c in merged.columns:
        cols.append(c)
print(merged[cols].head(30))