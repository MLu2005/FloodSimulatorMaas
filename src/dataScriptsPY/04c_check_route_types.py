import pandas as pd
from paths import PROCESSED_DIR

routes = pd.read_csv(PROCESSED_DIR / "maastricht_routes.csv", low_memory=False)
print(routes["route_type"].value_counts(dropna=False))