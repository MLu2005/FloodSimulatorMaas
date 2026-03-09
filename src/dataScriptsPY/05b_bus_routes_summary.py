import pandas as pd
from paths import PROCESSED_DIR

routes = pd.read_csv(PROCESSED_DIR / "maastricht_bus_routes.csv", low_memory=False)
master = pd.read_csv(PROCESSED_DIR / "maastricht_bus_route_master_patterns.csv", low_memory=False)

routes["route_id"] = routes["route_id"].astype(str)
master["route_id"] = master["route_id"].astype(str)

df = master.merge(routes[["route_id", "route_short_name", "route_long_name", "agency_name"]], on="route_id", how="left")
df = df.sort_values("master_count", ascending=False)

print(df[["route_id", "route_short_name", "route_long_name", "agency_name", "master_count"]].head(50))
print("\nUnique route_short_name:", df["route_short_name"].nunique())