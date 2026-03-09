from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent
DATA_DIR = SRC_DIR / "data"

RAW_DIR = DATA_DIR / "raw"

PROCESSED_DIR = DATA_DIR / "processed"
MAP_DIR = PROCESSED_DIR / "map"

GTFS_DIR = PROCESSED_DIR / "gtfs"
GTFS_RAW_DIR = GTFS_DIR / "raw"
GTFS_DERIVED_DIR = GTFS_DIR / "derived"

ANALYSIS_DIR = PROCESSED_DIR / "analysis"

for d in [RAW_DIR, MAP_DIR, GTFS_RAW_DIR, GTFS_DERIVED_DIR, ANALYSIS_DIR]:
    d.mkdir(parents=True, exist_ok=True)