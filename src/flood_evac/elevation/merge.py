# Co-authored-by: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import CRS
from rasterio.enums import Resampling
from rasterio.io import MemoryFile
from rasterio.merge import merge
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window

from flood_evac.elevation.types import RasterSource

TARGET_CRS = "EPSG:28992"
MERGED_NODATA = -9999.0
STATS_WINDOW_PIXELS = 16_000_000


# writer: Omar
def _open_sources_with_target_crs(sources: list[RasterSource], target_crs: str) -> tuple[list[rasterio.io.DatasetReader], list[WarpedVRT]]:
    base_handles: list[rasterio.io.DatasetReader] = []
    vrt_handles: list[WarpedVRT] = []
    for src in sources:
        ds = rasterio.open(src.path)
        base_handles.append(ds)
        ds_crs = CRS.from_user_input(ds.crs) if ds.crs else None
        if ds_crs is None:
            raise RuntimeError(f"Raster has no CRS: {src.path}")
        if str(ds_crs.to_string()).upper() == target_crs:
            vrt_handles.append(
                WarpedVRT(
                    ds,
                    crs=target_crs,
                    resampling=Resampling.bilinear,
                    nodata=MERGED_NODATA,
                )
            )
        else:
            vrt_handles.append(
                WarpedVRT(
                    ds,
                    crs=target_crs,
                    resampling=Resampling.bilinear,
                    nodata=MERGED_NODATA,
                )
            )
    return base_handles, vrt_handles


# writer: Omar
def _dataset_valid_stats(ds: rasterio.io.DatasetReader, nodata: float | None) -> dict[str, object]:
    valid_count = 0
    total = int(ds.width * ds.height)
    nodata_value = float(nodata) if nodata is not None else None
    for window in _iter_read_windows(ds):
        arr = ds.read(1, window=window, masked=False)
        valid = np.isfinite(arr)
        if nodata_value is not None and np.isfinite(nodata_value):
            valid &= arr != nodata_value
        valid_count += int(np.count_nonzero(valid))
    return {
        "width": int(ds.width),
        "height": int(ds.height),
        "crs": str(ds.crs),
        "nodata": float(nodata) if nodata is not None else None,
        "valid_count": valid_count,
        "total_count": total,
        "valid_ratio": float(valid_count / total) if total else 0.0,
    }


def _iter_read_windows(ds: rasterio.io.DatasetReader, max_pixels: int = STATS_WINDOW_PIXELS):
    rows_per_window = max(1, int(max_pixels // max(1, ds.width)))
    for row_off in range(0, ds.height, rows_per_window):
        height = min(rows_per_window, ds.height - row_off)
        yield Window(col_off=0, row_off=row_off, width=ds.width, height=height)


def _source_pixel_counts(ds: rasterio.io.DatasetReader) -> dict[str, int]:
    ahn_pixels = 0
    belgium_pixels = 0
    unresolved_pixels = 0
    for window in _iter_read_windows(ds):
        arr = ds.read(1, window=window, masked=False)
        ahn_pixels += int(np.count_nonzero(arr == 1))
        belgium_pixels += int(np.count_nonzero(arr == 2))
        unresolved_pixels += int(np.count_nonzero(arr == 0))
    return {
        "ahn_pixels": ahn_pixels,
        "belgium_pixels": belgium_pixels,
        "unresolved_pixels": unresolved_pixels,
    }


# writer: Omar
def build_merged_terrain(
    ahn_sources: list[RasterSource],
    belgium_sources: list[RasterSource],
    index_dir: Path,
) -> dict[str, object]:
    index_dir.mkdir(parents=True, exist_ok=True)
    if not ahn_sources and not belgium_sources:
        raise RuntimeError("No terrain sources provided for merge")

    ahn_base, ahn_vrt = _open_sources_with_target_crs(ahn_sources, TARGET_CRS)
    be_base, be_vrt = _open_sources_with_target_crs(belgium_sources, TARGET_CRS)
    try:
        all_vrt = ahn_vrt + be_vrt
        if not all_vrt:
            raise RuntimeError("No raster handles opened")

        # Use AHN resolution as primary if present, otherwise first available
        ref = ahn_vrt[0] if ahn_vrt else all_vrt[0]
        xres, yres = ref.res
        yres = abs(yres)
        left = min(ds.bounds.left for ds in all_vrt)
        bottom = min(ds.bounds.bottom for ds in all_vrt)
        right = max(ds.bounds.right for ds in all_vrt)
        top = max(ds.bounds.top for ds in all_vrt)
        bounds = (left, bottom, right, top)

        ahn_arr = None
        be_arr = None
        transform = None

        if ahn_vrt:
            ahn_arr, transform = merge(
                ahn_vrt,
                nodata=MERGED_NODATA,
                res=(xres, yres),
                bounds=bounds,
            )
        if be_vrt:
            be_arr, be_transform = merge(
                be_vrt,
                nodata=MERGED_NODATA,
                res=(xres, yres),
                bounds=bounds,
            )
            if transform is None:
                transform = be_transform

        if transform is None:
            raise RuntimeError("Failed to compute merge transform")

        if ahn_arr is None:
            ahn_arr = np.full_like(be_arr, MERGED_NODATA, dtype=np.float32)
        if be_arr is None:
            be_arr = np.full_like(ahn_arr, MERGED_NODATA, dtype=np.float32)

        ahn_band = ahn_arr[0].astype(np.float32, copy=False)
        be_band = be_arr[0].astype(np.float32, copy=False)
        ahn_valid = np.isfinite(ahn_band) & (~np.isclose(ahn_band, MERGED_NODATA))
        be_valid = np.isfinite(be_band) & (~np.isclose(be_band, MERGED_NODATA))

        merged_band = np.full_like(ahn_band, MERGED_NODATA, dtype=np.float32)
        source_band = np.zeros_like(ahn_band, dtype=np.uint8)
        # Default precedence: AHN first, then Belgium.
        merged_band[be_valid] = be_band[be_valid]
        source_band[be_valid] = 2
        merged_band[ahn_valid] = ahn_band[ahn_valid]
        source_band[ahn_valid] = 1

        profile = ref.profile.copy()
        profile.update(
            {
                "driver": "GTiff",
                "height": int(merged_band.shape[0]),
                "width": int(merged_band.shape[1]),
                "count": 1,
                "dtype": "float32",
                "crs": TARGET_CRS,
                "transform": transform,
                "nodata": MERGED_NODATA,
                "compress": "deflate",
            }
        )
        merged_tif = index_dir / "terrain_merged.tif"
        with rasterio.open(merged_tif, "w", **profile) as dst:
            dst.write(merged_band, 1)

        source_profile = profile.copy()
        source_profile.update({"dtype": "uint8", "nodata": 0})
        source_tif = index_dir / "terrain_source_map.tif"
        with rasterio.open(source_tif, "w", **source_profile) as dst:
            dst.write(source_band, 1)

        # Build stats on the merged products.
        with rasterio.open(merged_tif) as mds, rasterio.open(source_tif) as sds:
            merged_stats = _dataset_valid_stats(mds, MERGED_NODATA)
            source_counts = _source_pixel_counts(sds)

        source_inventory = []
        for src in ahn_sources + belgium_sources:
            source_inventory.append(
                {
                    "source_key": src.source_key,
                    "source_group": src.source_group,
                    "path": str(src.path),
                    "crs": src.crs,
                    "nodata": src.nodata,
                    "bounds_28992": src.bounds,
                    "dtype": src.dtype,
                    "width": src.width,
                    "height": src.height,
                }
            )

        meta = {
            "target_crs": TARGET_CRS,
            "nodata": MERGED_NODATA,
            "merged_raster": str(merged_tif),
            "source_map_raster": str(source_tif),
            "merged_stats": merged_stats,
            "source_pixel_counts": source_counts,
            "source_inventory": source_inventory,
        }
        (index_dir / "merge_metadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta
    finally:
        for ds in ahn_vrt + be_vrt:
            ds.close()
        for ds in ahn_base + be_base:
            ds.close()


# writer: Omar
def open_merged_datasets(index_dir: Path) -> tuple[rasterio.io.DatasetReader, rasterio.io.DatasetReader]:
    terrain = rasterio.open(index_dir / "terrain_merged.tif")
    source_map = rasterio.open(index_dir / "terrain_source_map.tif")
    return terrain, source_map
