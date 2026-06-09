# Co-authored-by: lars <lars.van.dijnen@gmail.com>
from __future__ import annotations

import json
import math
from pathlib import Path

import rasterio
import requests
from pyproj import CRS, Transformer
from shapely.geometry import box

from flood_evac.elevation.types import RasterSource

FLANDERS_WCS_URL = "https://geo.api.vlaanderen.be/dhmv/wcs"
FLANDERS_WCS_COVERAGE = "DHMVII_DTM_1m"


# writer: Omar
def _bounds_to_28992(bounds: tuple[float, float, float, float], src_crs: CRS) -> tuple[float, float, float, float]:
    if src_crs.to_epsg() == 28992:
        return bounds
    tf = Transformer.from_crs(src_crs, CRS.from_epsg(28992), always_xy=True)
    minx, miny, maxx, maxy = bounds
    x1, y1 = tf.transform(minx, miny)
    x2, y2 = tf.transform(maxx, maxy)
    return min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)


# writer: Omar
def _scan_dir(group: str, path: Path) -> list[RasterSource]:
    if not path.exists():
        return []
    out: list[RasterSource] = []
    for tif in sorted(path.rglob("*.tif")):
        with rasterio.open(tif) as ds:
            src_crs = CRS.from_user_input(ds.crs) if ds.crs else None
            if src_crs is None:
                continue
            bounds_28992 = _bounds_to_28992(
                (float(ds.bounds.left), float(ds.bounds.bottom), float(ds.bounds.right), float(ds.bounds.top)),
                src_crs,
            )
            out.append(
                RasterSource(
                    source_key=f"{group}:{tif.stem}",
                    source_group=group,
                    path=tif,
                    crs=str(ds.crs),
                    nodata=float(ds.nodata) if ds.nodata is not None else None,
                    width=int(ds.width),
                    height=int(ds.height),
                    bounds=bounds_28992,
                    dtype=str(ds.dtypes[0]),
                )
            )
    return out


# writer: Omar
def _intersect_aoi(sources: list[RasterSource], aoi_bounds_28992: tuple[float, float, float, float]) -> list[RasterSource]:
    aoi = box(*aoi_bounds_28992)
    return [s for s in sources if box(*s.bounds).intersects(aoi)]


# writer: Omar
def _to_31370_bounds(bounds_28992: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    tf = Transformer.from_crs(CRS.from_epsg(28992), CRS.from_epsg(31370), always_xy=True)
    minx, miny, maxx, maxy = bounds_28992
    xs = []
    ys = []
    for x, y in [(minx, miny), (minx, maxy), (maxx, miny), (maxx, maxy)]:
        tx, ty = tf.transform(x, y)
        xs.append(tx)
        ys.append(ty)
    return min(xs), min(ys), max(xs), max(ys)


# writer: Omar
def _iter_chunk_bounds(
    bounds: tuple[float, float, float, float],
    chunk_size_m: int,
) -> list[tuple[int, int, int, int]]:
    minx, miny, maxx, maxy = bounds
    x0 = int(math.floor(minx / chunk_size_m) * chunk_size_m)
    y0 = int(math.floor(miny / chunk_size_m) * chunk_size_m)
    x1 = int(math.ceil(maxx / chunk_size_m) * chunk_size_m)
    y1 = int(math.ceil(maxy / chunk_size_m) * chunk_size_m)
    out: list[tuple[int, int, int, int]] = []
    for x in range(x0, x1, chunk_size_m):
        for y in range(y0, y1, chunk_size_m):
            out.append((x, y, x + chunk_size_m, y + chunk_size_m))
    return out


# writer: Omar
def _download_flanders_chunk_wcs(
    bbox_31370: tuple[int, int, int, int],
    target: Path,
    timeout_s: float,
) -> bool:
    minx, miny, maxx, maxy = bbox_31370

    # Try WCS 1.0.0 first.
    params_100 = {
        "SERVICE": "WCS",
        "REQUEST": "GetCoverage",
        "VERSION": "1.0.0",
        "COVERAGE": FLANDERS_WCS_COVERAGE,
        "CRS": "EPSG:31370",
        "BBOX": f"{minx},{miny},{maxx},{maxy}",
        "WIDTH": str(maxx - minx),
        "HEIGHT": str(maxy - miny),
        "FORMAT": "GeoTIFF",
    }
    try:
        with requests.get(FLANDERS_WCS_URL, params=params_100, stream=True, timeout=timeout_s) as r:
            r.raise_for_status()
            ctype = (r.headers.get("Content-Type") or "").lower()
            if "xml" not in ctype and "html" not in ctype:
                with target.open("wb") as f:
                    for chunk in r.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
                return True
    except Exception:
        pass

    # Fallback: WCS 2.0.1.
    params_201 = [
        ("service", "WCS"),
        ("request", "GetCoverage"),
        ("version", "2.0.1"),
        ("coverageId", FLANDERS_WCS_COVERAGE),
        ("format", "image/tiff"),
        ("subset", f"x({minx},{maxx})"),
        ("subset", f"y({miny},{maxy})"),
    ]
    with requests.get(FLANDERS_WCS_URL, params=params_201, stream=True, timeout=timeout_s) as r:
        r.raise_for_status()
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "xml" in ctype or "html" in ctype:
            return False
        with target.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    return True


# writer: Omar
def download_belgium_official_sources_for_aoi(
    belgium_root: Path,
    aoi_bounds_28992: tuple[float, float, float, float],
    belgium_mode: str,
    chunk_size_m: int = 2000,
    timeout_s: float = 300.0,
) -> dict[str, object]:
    """
    Download Belgian official terrain chunks for the current AOI

    Currently implemented official auto-download:
    - Flanders/Brussels DHMV II DTM 1m via WCS

    Wallonia remains supported via local files or manifest workflow
    """
    meta: dict[str, object] = {
        "requested_mode": belgium_mode,
        "chunk_size_m": int(chunk_size_m),
        "flanders": {"attempted": 0, "downloaded": 0, "skipped": 0, "failed": 0},
        "wallonia": {"attempted": 0, "downloaded": 0, "skipped": 0, "failed": 0, "note": "not_auto_wired"},
    }
    if belgium_mode in {"none", "wallonia"}:
        return meta

    flanders_dir = belgium_root / "raw" / "flanders"
    flanders_dir.mkdir(parents=True, exist_ok=True)
    bounds_31370 = _to_31370_bounds(aoi_bounds_28992)
    chunks = _iter_chunk_bounds(bounds_31370, chunk_size_m=chunk_size_m)

    for minx, miny, maxx, maxy in chunks:
        name = f"flanders_dhmvii_dtm1m_x{minx}_{maxx}_y{miny}_{maxy}.tif"
        target = flanders_dir / name
        meta["flanders"]["attempted"] += 1
        if target.exists():
            meta["flanders"]["skipped"] += 1
            continue
        try:
            ok = _download_flanders_chunk_wcs((minx, miny, maxx, maxy), target=target, timeout_s=timeout_s)
            if not ok:
                meta["flanders"]["failed"] += 1
                if target.exists():
                    target.unlink(missing_ok=True)
                continue
            with rasterio.open(target) as ds:
                # Sanity-check that it's a readable GeoTIFF with a CRS.
                if ds.crs is None or ds.width == 0 or ds.height == 0:
                    raise RuntimeError("Downloaded file is not a valid raster tile")
            meta["flanders"]["downloaded"] += 1
        except Exception:
            meta["flanders"]["failed"] += 1
            target.unlink(missing_ok=True)

    return meta


# writer: Omar
def prepare_belgium_sources(
    belgium_root: Path,
    aoi_bounds_28992: tuple[float, float, float, float],
    belgium_mode: str,
) -> tuple[list[RasterSource], dict[str, object]]:
    flanders_dir = belgium_root / "raw" / "flanders"
    wallonia_dir = belgium_root / "raw" / "wallonia"

    flanders_all = _scan_dir("flanders", flanders_dir)
    wallonia_all = _scan_dir("wallonia", wallonia_dir)

    flanders_sel = _intersect_aoi(flanders_all, aoi_bounds_28992)
    wallonia_sel = _intersect_aoi(wallonia_all, aoi_bounds_28992)

    if belgium_mode == "none":
        selected: list[RasterSource] = []
    elif belgium_mode == "flanders":
        selected = flanders_sel
    elif belgium_mode == "wallonia":
        selected = wallonia_sel
    elif belgium_mode == "both":
        selected = flanders_sel + wallonia_sel
    elif belgium_mode == "auto":
        selected = flanders_sel + wallonia_sel
    else:
        raise ValueError(f"Unsupported belgium_mode: {belgium_mode}")

    meta = {
        "belgium_mode": belgium_mode,
        "flanders_all_count": int(len(flanders_all)),
        "wallonia_all_count": int(len(wallonia_all)),
        "flanders_intersect_count": int(len(flanders_sel)),
        "wallonia_intersect_count": int(len(wallonia_sel)),
        "selected_count": int(len(selected)),
        "selected_keys": [s.source_key for s in selected],
    }

    index_dir = belgium_root / "index"
    index_dir.mkdir(parents=True, exist_ok=True)
    (index_dir / "belgium_selection.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return selected, meta


# writer: Omar
def download_belgium_manifest(
    manifest_path: Path,
    belgium_root: Path,
    timeout_s: float = 300.0,
) -> dict[str, object]:
    """
    Download Belgian rasters listed in a local manifest JSON

    Manifest schema:
    {
      "flanders": [{"url": "...", "filename": "tile1.tif"}],
      "wallonia": [{"url": "...", "filename": "tile2.tif"}]
    }
    """
    if not manifest_path.exists():
        raise FileNotFoundError(f"Belgium manifest not found: {manifest_path}")
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))

    counts = {"downloaded": 0, "skipped": 0, "errors": 0}
    for group in ["flanders", "wallonia"]:
        target_dir = belgium_root / "raw" / group
        target_dir.mkdir(parents=True, exist_ok=True)
        for item in doc.get(group, []):
            url = item.get("url")
            filename = item.get("filename")
            if not url or not filename:
                counts["errors"] += 1
                continue
            target = target_dir / filename
            if target.exists():
                counts["skipped"] += 1
                continue
            try:
                with requests.get(url, stream=True, timeout=timeout_s) as response:
                    response.raise_for_status()
                    with target.open("wb") as f:
                        for chunk in response.iter_content(chunk_size=1024 * 1024):
                            if chunk:
                                f.write(chunk)
                counts["downloaded"] += 1
            except Exception:
                counts["errors"] += 1
    return counts
