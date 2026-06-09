# Co-authored-by: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

from pathlib import Path

import rasterio

from flood_evac.elevation.ahn4.augment import filter_tiles_for_aoi
from flood_evac.elevation.ahn4.pdok import download_tile_if_needed, fetch_and_parse_dtm_catalog
from flood_evac.elevation.types import RasterSource


# writer: Omar
def prepare_ahn_sources(
    ahn_root: Path,
    aoi_bounds_28992: tuple[float, float, float, float],
) -> tuple[list[RasterSource], dict[str, object]]:
    index_dir = ahn_root / "index"
    tiles_dir = ahn_root / "tiles"

    tile_catalog = fetch_and_parse_dtm_catalog(index_dir=index_dir)
    selected_tiles = filter_tiles_for_aoi(tile_catalog, aoi_bounds_28992=aoi_bounds_28992)
    if not selected_tiles:
        raise RuntimeError("No AHN tiles intersect AOI")

    downloaded = 0
    paths: list[Path] = []
    for tile in selected_tiles:
        path, did_download = download_tile_if_needed(tile, tiles_dir=tiles_dir)
        paths.append(path)
        if did_download:
            downloaded += 1

    out: list[RasterSource] = []
    for path in paths:
        with rasterio.open(path) as ds:
            out.append(
                RasterSource(
                    source_key=f"ahn:{path.stem}",
                    source_group="ahn",
                    path=path,
                    crs=str(ds.crs),
                    nodata=float(ds.nodata) if ds.nodata is not None else None,
                    width=int(ds.width),
                    height=int(ds.height),
                    bounds=(float(ds.bounds.left), float(ds.bounds.bottom), float(ds.bounds.right), float(ds.bounds.top)),
                    dtype=str(ds.dtypes[0]),
                )
            )

    meta = {
        "ahn_catalog_tiles": int(len(tile_catalog)),
        "ahn_intersecting_tiles": int(len(selected_tiles)),
        "ahn_downloaded_tiles": int(downloaded),
        "ahn_selected_tiles": [t.tile_id for t in selected_tiles],
    }
    return out, meta

