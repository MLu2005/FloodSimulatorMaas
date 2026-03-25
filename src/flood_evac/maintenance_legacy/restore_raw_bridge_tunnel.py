from pathlib import Path
import shutil
from datetime import datetime
import sys

import pandas as pd


def backup_file(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}__pre_restore_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(
            "Usage:\n"
            "  python restore_raw_bridge_tunnel.py <SOURCE_EDGES_PARQUET>"
        )

    source_edges_path = Path(sys.argv[1]).resolve()
    if not source_edges_path.exists():
        raise FileNotFoundError(f"Source file not found: {source_edges_path}")

    project_root = Path(__file__).resolve().parents[2]
    target_edges_path = project_root / "data" / "core" / "edges.parquet"
    backup_dir = project_root / "data" / "archive" / "backups"

    print(f"[INFO] Source edges: {source_edges_path}")
    print(f"[INFO] Target edges: {target_edges_path}")

    source_edges = pd.read_parquet(source_edges_path).copy()
    target_edges = pd.read_parquet(target_edges_path).copy()

    required = {"edge_id", "bridge", "tunnel"}
    missing_source = required - set(source_edges.columns)
    if missing_source:
        raise RuntimeError(f"Source edges missing columns: {sorted(missing_source)}")

    if "edge_id" not in target_edges.columns:
        raise RuntimeError("Target edges missing column: edge_id")

    src_subset = source_edges[["edge_id", "bridge", "tunnel"]].copy()
    src_subset = src_subset.drop_duplicates(subset=["edge_id"])

    backup_path = backup_file(target_edges_path, backup_dir)
    print(f"[OK] Backup target -> {backup_path}")

    # remove current possibly corrupted raw columns
    target_edges = target_edges.drop(columns=[c for c in ["bridge", "tunnel"] if c in target_edges.columns])

    # restore raw OSM bridge/tunnel from trusted source
    target_edges = target_edges.merge(src_subset, on="edge_id", how="left")

    if "bridge" not in target_edges.columns or "tunnel" not in target_edges.columns:
        raise RuntimeError("Restore failed: bridge/tunnel columns missing after merge")

    target_edges.to_parquet(target_edges_path)

    print("[OK] Restored raw bridge/tunnel into target edges.parquet")
    print(f"[OK] Saved: {target_edges_path}")
    print()
    print("[INFO] Restored raw bridge value counts:")
    print(target_edges["bridge"].astype("string").value_counts(dropna=False).head(20).to_string())
    print()
    print("[INFO] Restored raw tunnel value counts:")
    print(target_edges["tunnel"].astype("string").value_counts(dropna=False).head(20).to_string())


if __name__ == "__main__":
    main()