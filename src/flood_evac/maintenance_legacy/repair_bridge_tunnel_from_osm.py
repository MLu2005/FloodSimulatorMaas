from pathlib import Path
from datetime import datetime
import shutil
from typing import Any

import osmnx as ox
import pandas as pd


def backup_file(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}__pre_osm_repair_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def normalize_osmid(value: Any) -> list[int]:
    if value is None:
        return []
    try:
        if pd.isna(value):
            return []
    except Exception:
        pass

    if isinstance(value, list):
        out = []
        for x in value:
            try:
                out.append(int(x))
            except Exception:
                pass
        return out

    if isinstance(value, (tuple, set)):
        out = []
        for x in list(value):
            try:
                out.append(int(x))
            except Exception:
                pass
        return out

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null"}:
        return []

    # handle strings like "[123, 456]"
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
        if not text:
            return []
        parts = [p.strip() for p in text.split(",")]
        out = []
        for p in parts:
            try:
                out.append(int(float(p)))
            except Exception:
                pass
        return out

    # single value
    try:
        return [int(float(text))]
    except Exception:
        return []


def first_non_null(values: list[Any]) -> Any:
    for v in values:
        if v is None:
            continue
        try:
            if pd.isna(v):
                continue
        except Exception:
            pass
        return v
    return None


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    data_dir = project_root / "data"
    core_dir = data_dir / "core"
    backup_dir = data_dir / "archive" / "backups"

    edges_path = core_dir / "edges.parquet"
    study_area_path = core_dir / "study_area.geojson"

    print(f"[INFO] edges: {edges_path}")
    print(f"[INFO] study area: {study_area_path}")

    if not edges_path.exists():
        raise FileNotFoundError(f"Missing edges file: {edges_path}")
    if not study_area_path.exists():
        raise FileNotFoundError(f"Missing study area file: {study_area_path}")

    edges = pd.read_parquet(edges_path).copy()

    if "edge_id" not in edges.columns:
        raise RuntimeError("edges.parquet missing edge_id")
    if "osmid" not in edges.columns:
        raise RuntimeError("edges.parquet missing osmid")

    backup_path = backup_file(edges_path, backup_dir)
    print(f"[OK] Backup saved: {backup_path}")

    print("[INFO] Loading study area polygon...")
    study_area = ox.geocoder.geocode_to_gdf("Maastricht, Netherlands")

    # Prefer local study_area.geojson bounds if possible
    try:
        local_area = pd.read_json(study_area_path)
    except Exception:
        local_area = None

    print("[INFO] Downloading OSM road graph with tags...")
    G = ox.graph_from_place("Maastricht, Netherlands", network_type="drive")
    gdf_nodes, gdf_edges = ox.graph_to_gdfs(G)

    osm_lookup: dict[int, dict[str, Any]] = {}

    for _, row in gdf_edges.iterrows():
        osmids = normalize_osmid(row.get("osmid"))
        if not osmids:
            continue

        bridge_val = row.get("bridge")
        tunnel_val = row.get("tunnel")

        for oid in osmids:
            if oid not in osm_lookup:
                osm_lookup[oid] = {"bridge": [], "tunnel": []}
            osm_lookup[oid]["bridge"].append(bridge_val)
            osm_lookup[oid]["tunnel"].append(tunnel_val)

    print(f"[INFO] OSM ids indexed: {len(osm_lookup)}")

    restored_bridge = []
    restored_tunnel = []
    matched_edges = 0

    for _, row in edges.iterrows():
        osmids = normalize_osmid(row.get("osmid"))

        bridge_candidates = []
        tunnel_candidates = []

        for oid in osmids:
            if oid in osm_lookup:
                bridge_candidates.extend(osm_lookup[oid]["bridge"])
                tunnel_candidates.extend(osm_lookup[oid]["tunnel"])

        bridge_val = first_non_null(bridge_candidates)
        tunnel_val = first_non_null(tunnel_candidates)

        if bridge_val is not None or tunnel_val is not None:
            matched_edges += 1

        restored_bridge.append(bridge_val)
        restored_tunnel.append(tunnel_val)

    edges["bridge"] = restored_bridge
    edges["tunnel"] = restored_tunnel

    edges.to_parquet(edges_path)

    print()
    print(f"[OK] Restored raw bridge/tunnel into: {edges_path}")
    print(f"[INFO] matched edges by osmid: {matched_edges} / {len(edges)}")
    print()
    print("[INFO] bridge raw value counts:")
    print(edges["bridge"].astype("string").value_counts(dropna=False).head(20).to_string())
    print()
    print("[INFO] tunnel raw value counts:")
    print(edges["tunnel"].astype("string").value_counts(dropna=False).head(20).to_string())


if __name__ == "__main__":
    main()