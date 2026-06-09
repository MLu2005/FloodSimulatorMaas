from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import requests
from pyproj import Transformer
from shapely.geometry import shape


PDOK_AHN_ATOM_INDEX_URL = (
    "https://service.pdok.nl/rws/actueel-hoogtebestand-nederland/atom/index.xml"
)
ATOM_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "georss": "http://www.georss.org/georss",
}


@dataclass(frozen=True)
class AtomLink:
    href: str
    rel: str | None
    type: str | None
    title: str | None
    length: int | None
    bbox: tuple[float, float, float, float] | None


@dataclass(frozen=True)
class AtomEntry:
    entry_id: str | None
    title: str | None
    summary: str | None
    updated: str | None
    links: list[AtomLink]


@dataclass(frozen=True)
class TileRecord:
    tile_id: str
    href: str
    length: int | None
    bounds_28992: tuple[float, float, float, float]
    title: str | None


# writer: Omar
def _parse_bbox_from_link(value: str | None) -> tuple[float, float, float, float] | None:
    if not value:
        return None
    parts = value.replace(",", " ").split()
    if len(parts) != 4:
        return None
    nums = [float(x) for x in parts]
    return nums[0], nums[1], nums[2], nums[3]


# writer: Omar
def _to_int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


# writer: Omar
def _entry_to_dict(entry: AtomEntry) -> dict[str, Any]:
    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "summary": entry.summary,
        "updated": entry.updated,
        "links": [asdict(link) for link in entry.links],
    }


# writer: Omar
def fetch_text(url: str, timeout_s: float = 60.0) -> str:
    response = requests.get(url, timeout=timeout_s)
    response.raise_for_status()
    return response.text


# writer: Omar
def parse_atom_entries(xml_text: str) -> list[AtomEntry]:
    root = ET.fromstring(xml_text)
    entries: list[AtomEntry] = []
    for entry in root.findall("atom:entry", ATOM_NS):
        links: list[AtomLink] = []
        for link in entry.findall("atom:link", ATOM_NS):
            links.append(
                AtomLink(
                    href=link.attrib.get("href", ""),
                    rel=link.attrib.get("rel"),
                    type=link.attrib.get("type"),
                    title=link.attrib.get("title"),
                    length=_to_int(link.attrib.get("length")),
                    bbox=_parse_bbox_from_link(link.attrib.get("bbox")),
                )
            )
        entries.append(
            AtomEntry(
                entry_id=entry.findtext("atom:id", default=None, namespaces=ATOM_NS),
                title=entry.findtext("atom:title", default=None, namespaces=ATOM_NS),
                summary=entry.findtext("atom:summary", default=None, namespaces=ATOM_NS),
                updated=entry.findtext("atom:updated", default=None, namespaces=ATOM_NS),
                links=links,
            )
        )
    return entries


# writer: Omar
def find_dtm_feed_url(top_entries: list[AtomEntry]) -> str:
    for entry in top_entries:
        title = (entry.title or "").lower()
        summary = (entry.summary or "").lower()
        if "terrain model" not in title and "dtm" not in title and "maaiveld" not in summary:
            continue
        for link in entry.links:
            if link.rel in {"alternate", "self"} and link.href.endswith(".xml"):
                return link.href
    raise RuntimeError("Could not find AHN4 DTM feed URL from top-level ATOM feed")


# writer: Omar
def _find_index_json_url(dtm_entries: list[AtomEntry]) -> str | None:
    for entry in dtm_entries:
        for link in entry.links:
            if link.rel == "index" and link.href.lower().endswith(".json"):
                return link.href
    return None


# writer: Omar
def _tile_id_from_href(href: str) -> str:
    name = href.rsplit("/", 1)[-1]
    if name.lower().endswith(".tif"):
        name = name[:-4]
    return name


# writer: Omar
def _section_links_from_dtm_entries(dtm_entries: list[AtomEntry]) -> dict[str, AtomLink]:
    out: dict[str, AtomLink] = {}
    for entry in dtm_entries:
        title = (entry.title or "").lower()
        if "terrain" not in title and "dtm" not in title and "maaiveld" not in (entry.summary or "").lower():
            continue
        for link in entry.links:
            if link.rel != "section":
                continue
            if not link.href.lower().endswith(".tif"):
                continue
            out[_tile_id_from_href(link.href)] = link
    return out


# writer: Omar
def _build_tiles_from_kaartblad_index(
    index_json_text: str,
    section_links: dict[str, AtomLink],
) -> list[TileRecord]:
    doc = json.loads(index_json_text)
    features = doc.get("features", [])
    tiles: list[TileRecord] = []
    for feature in features:
        properties = feature.get("properties", {})
        geom = feature.get("geometry")
        if not geom:
            continue
        tile_geom = shape(geom)
        minx, miny, maxx, maxy = tile_geom.bounds

        raw_name = properties.get("kaartbladNr") or properties.get("name") or ""
        tile_id = str(raw_name).replace(".tif", "")
        link = section_links.get(tile_id)
        href = link.href if link else properties.get("url", "")
        length = link.length if link and link.length is not None else _to_int(properties.get("length"))
        title = link.title if link and link.title else properties.get("title")

        if not href:
            continue
        tiles.append(
            TileRecord(
                tile_id=tile_id,
                href=href,
                length=length,
                bounds_28992=(float(minx), float(miny), float(maxx), float(maxy)),
                title=title,
            )
        )
    return tiles


# writer: Omar
def _build_tiles_from_section_links(section_links: dict[str, AtomLink]) -> list[TileRecord]:
    to_rd = Transformer.from_crs("EPSG:4326", "EPSG:28992", always_xy=True)
    tiles: list[TileRecord] = []
    for tile_id, link in section_links.items():
        if link.bbox is None:
            continue
        min_lon, min_lat, max_lon, max_lat = link.bbox
        x1, y1 = to_rd.transform(min_lon, min_lat)
        x2, y2 = to_rd.transform(max_lon, max_lat)
        minx, maxx = sorted([x1, x2])
        miny, maxy = sorted([y1, y2])
        tiles.append(
            TileRecord(
                tile_id=tile_id,
                href=link.href,
                length=link.length,
                bounds_28992=(minx, miny, maxx, maxy),
                title=link.title,
            )
        )
    return tiles


# writer: Omar
def persist_feed_metadata(
    out_dir: Path,
    top_xml: str,
    top_entries: list[AtomEntry],
    dtm_xml: str,
    dtm_entries: list[AtomEntry],
    index_json_text: str | None,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.xml").write_text(top_xml, encoding="utf-8")
    (out_dir / "dtm_05m.xml").write_text(dtm_xml, encoding="utf-8")
    if index_json_text is not None:
        (out_dir / "kaartbladindex.json").write_text(index_json_text, encoding="utf-8")

    (out_dir / "index_parsed.json").write_text(
        json.dumps([_entry_to_dict(e) for e in top_entries], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (out_dir / "dtm_05m_parsed.json").write_text(
        json.dumps([_entry_to_dict(e) for e in dtm_entries], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


# writer: Omar
def fetch_and_parse_dtm_catalog(index_dir: Path) -> list[TileRecord]:
    top_xml = fetch_text(PDOK_AHN_ATOM_INDEX_URL)
    top_entries = parse_atom_entries(top_xml)
    dtm_url = find_dtm_feed_url(top_entries)

    dtm_xml = fetch_text(dtm_url)
    dtm_entries = parse_atom_entries(dtm_xml)

    section_links = _section_links_from_dtm_entries(dtm_entries)
    if not section_links:
        raise RuntimeError("No DTM section tile links found in DTM feed")

    index_json_url = _find_index_json_url(dtm_entries)
    index_json_text: str | None = None
    tiles: list[TileRecord] = []
    if index_json_url is not None:
        index_json_text = fetch_text(index_json_url)
        tiles = _build_tiles_from_kaartblad_index(index_json_text, section_links)

    if not tiles:
        tiles = _build_tiles_from_section_links(section_links)

    persist_feed_metadata(
        out_dir=index_dir,
        top_xml=top_xml,
        top_entries=top_entries,
        dtm_xml=dtm_xml,
        dtm_entries=dtm_entries,
        index_json_text=index_json_text,
    )

    (index_dir / "dtm_tiles_catalog.json").write_text(
        json.dumps([asdict(t) for t in tiles], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return tiles


# writer: Omar
def download_tile_if_needed(tile: TileRecord, tiles_dir: Path, timeout_s: float = 300.0) -> tuple[Path, bool]:
    tiles_dir.mkdir(parents=True, exist_ok=True)
    target = tiles_dir / f"{tile.tile_id}.tif"

    if target.exists():
        if tile.length is None:
            return target, False
        if target.stat().st_size == tile.length:
            return target, False

    with requests.get(tile.href, stream=True, timeout=timeout_s) as response:
        response.raise_for_status()
        with target.open("wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)
    return target, True
