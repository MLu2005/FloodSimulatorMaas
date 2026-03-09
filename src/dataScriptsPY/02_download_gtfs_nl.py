import urllib.request
from pathlib import Path

GTFS_URL = "https://gtfs.ovapi.nl/gtfs-nl.zip"

def main():
    out = Path("../data/raw/gtfs-nl.zip")
    out.parent.mkdir(parents=True, exist_ok=True)

    print("Downloading GTFS NL...")
    urllib.request.urlretrieve(GTFS_URL, out)
    print("Saved:", out)

if __name__ == "__main__":
    main()