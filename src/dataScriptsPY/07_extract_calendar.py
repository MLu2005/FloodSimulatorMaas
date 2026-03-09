import pandas as pd
import zipfile
from paths import RAW_DIR, PROCESSED_DIR

def read_gtfs(zf, name):
    with zf.open(name) as f:
        return pd.read_csv(f, low_memory=False)

def main():
    zf = zipfile.ZipFile(RAW_DIR / "gtfs-nl.zip", "r")
    names = set(zf.namelist())

    if "calendar.txt" in names:
        cal = read_gtfs(zf, "calendar.txt")
        cal.to_csv(PROCESSED_DIR / "gtfs_calendar.csv", index=False)
        print("Saved gtfs_calendar.csv rows=", len(cal))
    else:
        print("No calendar.txt in feed")

    if "calendar_dates.txt" in names:
        cald = read_gtfs(zf, "calendar_dates.txt")
        cald.to_csv(PROCESSED_DIR / "gtfs_calendar_dates.csv", index=False)
        print("Saved gtfs_calendar_dates.csv rows=", len(cald))
    else:
        print("No calendar_dates.txt in feed")

if __name__ == "__main__":
    main()