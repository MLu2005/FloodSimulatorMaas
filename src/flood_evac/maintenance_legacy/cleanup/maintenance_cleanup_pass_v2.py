from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

ACTIVE_PIPELINE = {
    "detect_road_water_crossings.py",
    "detect_topological_intersections.py",
    "sync_authoritative_core.py",
    "rebuild_clean_final_core.py",
    "qa_check_data_consistency.py",
    "rebuild_all_data.py",
    "maintenance_cleanup_pass.py",
    "maintenance_cleanup_pass_v2.py",
}

MOVE_TO_LEGACY = {
    "build_canonical_network.py",
    "download_network.py",
    "enrich_canonical_edges.py",
    "extract_prototype_water.py",
    "finalize_data_package.py",
    "inspect_canonical_network.py",
    "inspect_network.py",
    "rebuild_prototype_canonical.py",
    "repair_bridge_tunnel_from_osm.py",
    "restore_raw_bridge_tunnel.py",
    "write_data_dictionary.py",
    "write_preprocessing_manifest.py",
}

ALLOWED_DATA_CORE = {
    "edges.parquet",
    "nodes.parquet",
    "edges_clean.parquet",
    "nodes_clean.parquet",
    "study_area.geojson",
    "preprocessing_manifest.json",
    "data_dictionary.txt",
}

ALLOWED_DATA_LAYERS = {
    "water.parquet",
    "road_water_crossings.parquet",
    "road_water_crossings_agg.parquet",
    "topological_nodes.parquet",
    "topological_intersections.parquet",
}

PROCESSED_KEEP = {
    "maintenance_cleanup_report.txt",
}

BACKUP_KEEP_LATEST_PER_PREFIX = 2


def log(msg: str) -> None:
    print(msg)


def require_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise RuntimeError(f"{name} missing required columns: {missing}")


def osm_tag_to_bool(value: Any) -> bool:
    if value is None:
        return False
    try:
        if pd.isna(value):
            return False
    except Exception:
        pass
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {"", "none", "nan", "null", "no", "false", "0"}:
        return False
    if text in {"yes", "true", "1"}:
        return True
    return True


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def write_text(path: Path, text: str, apply: bool) -> None:
    log(f"[WRITE] {path}")
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def move_versioned(path: Path, target_dir: Path, apply: bool) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{path.name}__{stamp()}"
    log(f"[MOVE] {path} -> {target}")
    if apply:
        shutil.move(str(path), str(target))
    return target


def move_plain(path: Path, target_dir: Path, apply: bool) -> Path:
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / path.name
    if target.exists():
        target = target_dir / f"{path.stem}__{stamp()}{path.suffix}"
    log(f"[MOVE] {path} -> {target}")
    if apply:
        shutil.move(str(path), str(target))
    return target


def remove_path(path: Path, apply: bool) -> None:
    if not path.exists():
        return
    log(f"[REMOVE] {path}")
    if apply:
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()


def refresh_helper_columns(project_root: Path, apply: bool) -> dict[str, int]:
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"

    edges_path = core_dir / "edges.parquet"
    nodes_path = core_dir / "nodes.parquet"
    topo_nodes_path = layers_dir / "topological_nodes.parquet"

    edges = pd.read_parquet(edges_path).copy()
    nodes = pd.read_parquet(nodes_path).copy()
    topo_nodes = pd.read_parquet(topo_nodes_path).copy()

    require_columns(edges, ["edge_id", "bridge", "tunnel"], "edges")
    require_columns(nodes, ["node_id"], "nodes")
    require_columns(topo_nodes, ["node_id", "node_class"], "topological_nodes")

    edges["has_bridge_tag"] = edges["bridge"].apply(osm_tag_to_bool)
    edges["has_tunnel_tag"] = edges["tunnel"].apply(osm_tag_to_bool)

    topo_lookup = (
        topo_nodes[["node_id", "node_class"]]
        .drop_duplicates(subset=["node_id"])
        .set_index("node_id")["node_class"]
        .to_dict()
    )
    nodes["node_class"] = nodes["node_id"].map(topo_lookup)
    nodes["is_intersection"] = nodes["node_class"].isin(["intersection", "major_intersection"])
    nodes["is_major_intersection"] = nodes["node_class"].eq("major_intersection")

    if apply:
        edges.to_parquet(edges_path)
        nodes.to_parquet(nodes_path)

    return {
        "bridge_tag_edges": int(edges["has_bridge_tag"].sum()),
        "tunnel_tag_edges": int(edges["has_tunnel_tag"].sum()),
        "major_intersection_nodes": int(nodes["is_major_intersection"].sum()),
        "intersection_nodes": int(nodes["is_intersection"].sum()),
    }


def refresh_manifest(project_root: Path, apply: bool) -> dict[str, Any]:
    core_dir = project_root / "data" / "core"
    layers_dir = project_root / "data" / "layers"
    manifest_path = core_dir / "preprocessing_manifest.json"

    edges = pd.read_parquet(core_dir / "edges.parquet")
    nodes = pd.read_parquet(core_dir / "nodes.parquet")
    edges_clean = pd.read_parquet(core_dir / "edges_clean.parquet")
    nodes_clean = pd.read_parquet(core_dir / "nodes_clean.parquet")
    crossings = pd.read_parquet(layers_dir / "road_water_crossings.parquet")
    crossings_agg = pd.read_parquet(layers_dir / "road_water_crossings_agg.parquet")
    topo_nodes = pd.read_parquet(layers_dir / "topological_nodes.parquet")

    manifest = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "core": {
            "nodes_rows": int(len(nodes)),
            "edges_rows": int(len(edges)),
            "nodes_clean_rows": int(len(nodes_clean)),
            "edges_clean_rows": int(len(edges_clean)),
        },
        "layers": {
            "water_crossing_relations": int(len(crossings)),
            "water_crossing_edges": int(crossings_agg["crosses_water_bool"].sum()),
            "water_crossing_count_gt_1": int((crossings_agg["crosses_water_count_raw"] > 1).sum()),
            "topology_counts": {
                "intersection": int((topo_nodes["node_class"] == "intersection").sum()),
                "major_intersection": int((topo_nodes["node_class"] == "major_intersection").sum()),
                "connector": int((topo_nodes["node_class"] == "connector").sum()),
                "endpoint": int((topo_nodes["node_class"] == "endpoint").sum()),
            },
        },
        "semantics": {
            "bridge_osm_edges": int(edges_clean["bridge_osm_bool"].sum()),
            "tunnel_osm_edges": int(edges_clean["tunnel_osm_bool"].sum()),
            "crosses_water_edges": int(edges_clean["crosses_water_bool"].sum()),
            "water_count_gt_1": int((edges_clean["crosses_water_count_raw"] > 1).sum()),
        },
    }

    write_text(manifest_path, json.dumps(manifest, indent=2), apply)
    return manifest


def refresh_dictionary(project_root: Path, apply: bool) -> Path:
    path = project_root / "data" / "core" / "data_dictionary.txt"
    text = """CORE DATA DICTIONARY

AUTHORITATIVE CORE
- nodes.parquet: authoritative node table for the cleaned road-network baseline
- edges.parquet: authoritative edge table for the cleaned road-network baseline
- study_area.geojson: study area geometry
- preprocessing_manifest.json: current counts and rebuild metadata

CORE NODES IMPORTANT COLUMNS
- node_id: unique node identifier
- x, y: projected coordinates
- geometry: node geometry
- street_count: street count aligned to current topology layer
- node_class: endpoint / connector / intersection / major_intersection
- is_intersection: helper boolean derived from node_class
- is_major_intersection: helper boolean derived from node_class

CORE EDGES IMPORTANT COLUMNS
- edge_id: unique edge identifier
- u, v: source and target node ids
- osmid: original OSM way id or ids
- highway: OSM highway classification
- length: edge length
- bridge: raw OSM bridge tag value
- tunnel: raw OSM tunnel tag value
- has_bridge_tag: helper boolean derived from bridge
- has_tunnel_tag: helper boolean derived from tunnel
- water_crossing_count: helper count synchronized from layers/road_water_crossings_agg.parquet
- is_water_crossing_candidate: helper boolean synchronized from layers/road_water_crossings_agg.parquet

CONVENIENCE / QA TABLES
- nodes_clean.parquet: derived cleaned node view for QA / downstream convenience
- edges_clean.parquet: derived cleaned edge view for QA / downstream convenience

CLEAN EDGE SEMANTICS
- bridge_osm_raw / tunnel_osm_raw: raw OSM bridge/tunnel semantics copied into edges_clean
- bridge_osm_bool / tunnel_osm_bool: normalized booleans derived from raw OSM values
- crosses_water_count_raw / crosses_water_bool: synchronized water crossing aggregate
- structure_semantics: none / bridge_over_water / bridge_nonwater / water_crossing_unmapped
- model_bridge_flag / model_tunnel_flag: model-facing helper flags separate from raw OSM semantics

LAYERS
- water.parquet: water geometry layer
- road_water_crossings.parquet: raw edge-water crossing relations
- road_water_crossings_agg.parquet: aggregated crossing counts per edge
- topological_nodes.parquet: topology classification layer for nodes
- topological_intersections.parquet: subset/view of topological intersection nodes
"""
    write_text(path, text, apply)
    return path


def compact_backups(project_root: Path, apply: bool) -> tuple[int, int, int, Path]:
    archive_dir = project_root / "data" / "archive"
    backups_dir = archive_dir / "backups"
    compact_dir = archive_dir / "backups_compacted"
    index_path = archive_dir / "ARCHIVE_INDEX.md"

    kept_unique = 0
    moved_duplicates = 0
    removed_old = 0

    if backups_dir.exists():
        seen: dict[str, Path] = {}
        files = sorted([p for p in backups_dir.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)

        # first move exact duplicates by hash
        for f in files:
            digest = sha256_file(f)
            if digest in seen:
                compact_dir.mkdir(parents=True, exist_ok=True)
                target = compact_dir / f.name
                log(f"[MOVE] {f} -> {target}")
                if apply:
                    shutil.move(str(f), str(target))
                moved_duplicates += 1
            else:
                seen[digest] = f

        # then keep only N latest per logical prefix among remaining files
        remaining = sorted([p for p in backups_dir.iterdir() if p.is_file()], key=lambda p: p.stat().st_mtime, reverse=True)
        grouped: dict[str, list[Path]] = {}
        for f in remaining:
            name = f.name
            if "__backup_" in name:
                prefix = name.split("__backup_")[0]
            elif "__pre_osm_repair_" in name:
                prefix = name.split("__pre_osm_repair_")[0]
            else:
                prefix = f.stem
            grouped.setdefault(prefix, []).append(f)

        for prefix, files_for_prefix in grouped.items():
            for idx, f in enumerate(files_for_prefix):
                if idx < BACKUP_KEEP_LATEST_PER_PREFIX:
                    kept_unique += 1
                else:
                    compact_dir.mkdir(parents=True, exist_ok=True)
                    target = compact_dir / f.name
                    log(f"[MOVE] {f} -> {target}")
                    if apply:
                        shutil.move(str(f), str(target))
                    removed_old += 1

    index = "\n".join([
        "# Archive Index",
        "",
        f"Generated at: {datetime.now().isoformat(timespec='seconds')}",
        "",
        f"- unique backup files kept in archive/backups: {kept_unique}",
        f"- duplicate backup files moved to archive/backups_compacted: {moved_duplicates}",
        f"- older surplus backup files moved to archive/backups_compacted: {removed_old}",
        "",
        "Working data:",
        "- data/core",
        "- data/layers",
        "",
        "Archive areas:",
        "- data/archive/backups",
        "- data/archive/backups_compacted",
        "- data/archive/deprecated",
        "- data/archive/cleanup_holding",
        "",
    ])
    write_text(index_path, index, apply)
    return kept_unique, moved_duplicates, removed_old, index_path


def cleanup_data_tree(project_root: Path, apply: bool) -> dict[str, list[str]]:
    data_dir = project_root / "data"
    cleanup_holding = data_dir / "archive" / "cleanup_holding"
    moved: list[str] = []
    removed: list[str] = []

    notes = data_dir / "canonical_network_schema_notes.txt"
    if notes.exists():
        moved.append(str(move_versioned(notes, cleanup_holding, apply)))

    processed_dir = data_dir / "processed"
    if processed_dir.exists():
        for child in list(processed_dir.iterdir()):
            if child.name in PROCESSED_KEEP:
                continue
            moved.append(str(move_versioned(child, cleanup_holding, apply)))
        if apply:
            processed_dir.mkdir(parents=True, exist_ok=True)

    # report unexpected top-level files under core/layers
    core_dir = data_dir / "core"
    layers_dir = data_dir / "layers"
    for child in core_dir.iterdir():
        if child.is_file() and child.name not in ALLOWED_DATA_CORE:
            moved.append(str(move_versioned(child, cleanup_holding, apply)))
    for child in layers_dir.iterdir():
        if child.is_file() and child.name not in ALLOWED_DATA_LAYERS:
            moved.append(str(move_versioned(child, cleanup_holding, apply)))

    return {"moved": moved, "removed": removed}


def cleanup_code_tree(project_root: Path, apply: bool) -> dict[str, list[str]]:
    src_dir = project_root / "src"
    flood_dir = src_dir / "flood_evac"
    legacy_dir = flood_dir / "maintenance_legacy"

    moved: list[str] = []
    removed: list[str] = []

    cache_dir = flood_dir / "cache"
    if cache_dir.exists():
        log(f"[REMOVE] {cache_dir}")
        if apply:
            shutil.rmtree(cache_dir)
        removed.append(str(cache_dir))

    for name in MOVE_TO_LEGACY:
        p = flood_dir / name
        if p.exists():
            moved.append(str(move_plain(p, legacy_dir, apply)))

    STRAY_ROOT_SCRIPTS = {
        "repair_bridge_tunnel_from_osm.py",
        "restore_raw_bridge_tunnel.py",
        "rebuild_all_data.py",
        "werwerRebuild_all_data.py",
    }

    for p in src_dir.glob("*.py"):
        if p.name in STRAY_ROOT_SCRIPTS:
            moved.append(str(move_plain(p, legacy_dir, apply)))

    # warn/move any unexpected script in flood_evac root that is not active and not already legacy
    for p in flood_dir.glob("*.py"):
        if p.name not in ACTIVE_PIPELINE and p.name not in MOVE_TO_LEGACY:
            # leave unknown custom files alone, only report
            log(f"[WARN] Unclassified script left in place: {p}")

    readme_path = flood_dir / "README_ACTIVE_PIPELINE.md"
    readme = "\n".join([
        "# Active Pipeline",
        "",
        "Use these scripts as the active working pipeline:",
        "- detect_road_water_crossings.py",
        "- detect_topological_intersections.py",
        "- sync_authoritative_core.py",
        "- rebuild_clean_final_core.py",
        "- qa_check_data_consistency.py",
        "- rebuild_all_data.py",
        "- maintenance_cleanup_pass.py",
        "- maintenance_cleanup_pass_v2.py",
        "",
        "Scripts moved to maintenance_legacy are not part of the normal day-to-day rebuild path.",
        "",
        "Authoritative data:",
        "- data/core",
        "- data/layers",
        "",
        "Convenience / QA views:",
        "- data/core/nodes_clean.parquet",
        "- data/core/edges_clean.parquet",
        "",
    ])
    write_text(readme_path, readme, apply)

    return {"moved": moved, "removed": removed}


def write_report(project_root: Path, helper_stats: dict[str, int], manifest: dict[str, Any], data_cleanup: dict[str, list[str]], code_cleanup: dict[str, list[str]], compact: tuple[int, int, int, Path], apply: bool) -> Path:
    processed_dir = project_root / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    path = processed_dir / "maintenance_cleanup_report.txt"
    kept, dup_moved, old_moved, index_path = compact

    lines = [
        "MAINTENANCE CLEANUP REPORT",
        "",
        f"generated_at={datetime.now().isoformat(timespec='seconds')}",
        f"mode={'APPLY' if apply else 'DRY RUN'}",
        "",
        "HELPER COLUMN STATS",
    ]
    for k, v in helper_stats.items():
        lines.append(f"{k}={v}")
    lines += [
        "",
        "MANIFEST SEMANTICS",
        f"bridge_osm_edges={manifest['semantics']['bridge_osm_edges']}",
        f"tunnel_osm_edges={manifest['semantics']['tunnel_osm_edges']}",
        f"crosses_water_edges={manifest['semantics']['crosses_water_edges']}",
        f"water_count_gt_1={manifest['semantics']['water_count_gt_1']}",
        "",
        "ARCHIVE",
        f"unique_backup_files_kept={kept}",
        f"duplicate_backup_files_moved={dup_moved}",
        f"older_surplus_backup_files_moved={old_moved}",
        f"archive_index={index_path}",
        "",
        "DATA MOVED",
    ]
    lines.extend(data_cleanup["moved"] or ["<none>"])
    lines += ["", "DATA REMOVED"]
    lines.extend(data_cleanup["removed"] or ["<none>"])
    lines += ["", "CODE MOVED"]
    lines.extend(code_cleanup["moved"] or ["<none>"])
    lines += ["", "CODE REMOVED"]
    lines.extend(code_cleanup["removed"] or ["<none>"])

    write_text(path, "\n".join(lines), apply)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="One-shot maintenance and cleanup pass v2.")
    parser.add_argument("--project-root", default=None, help="Project root. Defaults to auto-detect from script location.")
    parser.add_argument("--apply", action="store_true", help="Apply changes. Without this flag, dry-run only.")
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve() if args.project_root else Path(__file__).resolve().parents[2]
    apply = args.apply

    log(f"[INFO] Project root: {project_root}")
    log(f"[INFO] Mode: {'APPLY' if apply else 'DRY RUN'}")

    helper_stats = refresh_helper_columns(project_root, apply)
    manifest = refresh_manifest(project_root, apply)
    dictionary_path = refresh_dictionary(project_root, apply)
    compact = compact_backups(project_root, apply)
    data_cleanup = cleanup_data_tree(project_root, apply)
    code_cleanup = cleanup_code_tree(project_root, apply)
    report = write_report(project_root, helper_stats, manifest, data_cleanup, code_cleanup, compact, apply)

    log("[OK] Maintenance cleanup v2 completed.")
    log(f"[OK] Updated data dictionary: {dictionary_path}")
    log(f"[OK] Wrote archive index: {compact[3]}")
    log(f"[OK] Wrote cleanup report: {report}")


if __name__ == "__main__":
    main()
