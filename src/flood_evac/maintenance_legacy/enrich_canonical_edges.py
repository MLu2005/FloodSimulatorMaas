from pathlib import Path
from typing import Any

import pandas as pd


def normalize_scalar_like(value: Any) -> str | None:
    if value is None:
        return None

    try:
        if pd.isna(value):
            return None
    except Exception:
        pass

    if isinstance(value, (list, tuple, set)):
        if len(value) == 0:
            return None
        return str(list(value))

    if isinstance(value, dict):
        if len(value) == 0:
            return None
        return str(value)

    text = str(value).strip()
    if text == "":
        return None
    return text


def parse_maxspeed_to_kph(value: Any) -> float | None:
    text = normalize_scalar_like(value)
    if text is None:
        return None

    text = text.lower()

    if text.startswith("[") and text.endswith("]"):
        text = text.strip("[]").split(",")[0].strip().strip("'").strip('"').lower()

    parts = text.split()
    if not parts:
        return None

    try:
        speed = float(parts[0])
    except ValueError:
        return None

    if "mph" in text:
        speed *= 1.60934

    return speed


def estimate_speed_kph(highway: Any, maxspeed: Any) -> tuple[float, bool]:
    parsed = parse_maxspeed_to_kph(maxspeed)
    if parsed is not None:
        return parsed, False

    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        return 100.0, True
    if "trunk" in hw:
        return 80.0, True
    if "primary" in hw:
        return 50.0, True
    if "secondary" in hw:
        return 50.0, True
    if "tertiary" in hw:
        return 40.0, True
    if "living_street" in hw:
        return 15.0, True
    if "residential" in hw:
        return 30.0, True
    if "unclassified" in hw:
        return 30.0, True

    return 30.0, True


def estimate_lanes(raw_lanes: Any, highway: Any) -> tuple[int, bool]:
    text = normalize_scalar_like(raw_lanes)

    if text is not None:
        if text.startswith("[") and text.endswith("]"):
            text = text.strip("[]").split(",")[0].strip().strip("'").strip('"')
        try:
            return max(1, int(float(text))), False
        except ValueError:
            pass

    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        return 2, True
    if "trunk" in hw:
        return 2, True
    if "primary" in hw:
        return 2, True
    if "secondary" in hw:
        return 1, True
    if "tertiary" in hw:
        return 1, True

    return 1, True


def estimate_capacity_veh_per_hour(highway: Any, lanes_est: int) -> tuple[int, bool]:
    hw = normalize_scalar_like(highway)
    hw = hw.lower() if hw is not None else ""

    if "motorway" in hw:
        base_per_lane = 1800
    elif "trunk" in hw or "primary" in hw:
        base_per_lane = 1400
    elif "secondary" in hw:
        base_per_lane = 1200
    elif "tertiary" in hw:
        base_per_lane = 1000
    else:
        base_per_lane = 600

    return int(lanes_est * base_per_lane), True


def estimate_storage_capacity_veh(length_m: float, lanes_est: int) -> int:
    # rough mesoscopic heuristic:
    # assume about 7.5 meters per queued vehicle incl. spacing
    return max(1, int(length_m / 7.5) * max(1, lanes_est))


def main() -> None:
    project_root = Path(__file__).resolve().parents[2]
    processed_dir = project_root / "data" / "processed"

    edges_path = processed_dir / "canonical_edges.parquet"
    edges = pd.read_parquet(edges_path).copy()

    print("[INFO] Enriching canonical edges...")

    speed_results = edges.apply(
        lambda row: estimate_speed_kph(row.get("highway"), row.get("maxspeed")),
        axis=1,
    )
    edges["speed_kph"] = speed_results.apply(lambda x: x[0])
    edges["imputed_speed_flag"] = speed_results.apply(lambda x: x[1])

    lane_results = edges.apply(
        lambda row: estimate_lanes(row.get("lanes"), row.get("highway")),
        axis=1,
    )
    edges["lanes_est"] = lane_results.apply(lambda x: x[0])
    edges["imputed_lanes_flag"] = lane_results.apply(lambda x: x[1])

    capacity_results = edges.apply(
        lambda row: estimate_capacity_veh_per_hour(row.get("highway"), int(row["lanes_est"])),
        axis=1,
    )
    edges["capacity_veh_per_hour"] = capacity_results.apply(lambda x: x[0])
    edges["imputed_capacity_flag"] = capacity_results.apply(lambda x: x[1])

    edges["service_capacity_vps"] = edges["capacity_veh_per_hour"] / 3600.0
    edges["storage_capacity_veh"] = edges.apply(
        lambda row: estimate_storage_capacity_veh(float(row["length"]), int(row["lanes_est"])),
        axis=1,
    )
    edges["ff_time_sec"] = edges["length"] / (edges["speed_kph"] * 1000 / 3600)

    out_path = processed_dir / "canonical_edges.parquet"
    edges.to_parquet(out_path)

    summary_path = processed_dir / "canonical_edges_enrichment_summary.txt"
    summary_text = (
        "CANONICAL EDGES ENRICHMENT SUMMARY\n\n"
        f"rows={len(edges)}\n"
        f"imputed_speed={int(edges['imputed_speed_flag'].sum())}\n"
        f"imputed_lanes={int(edges['imputed_lanes_flag'].sum())}\n"
        f"imputed_capacity={int(edges['imputed_capacity_flag'].sum())}\n\n"
        "service_capacity_vps = capacity_veh_per_hour / 3600\n"
        "storage_capacity_veh = floor(length_m / 7.5) * lanes_est\n"
    )
    summary_path.write_text(summary_text, encoding="utf-8")

    preview_cols = [
        c for c in [
            "edge_id", "u", "v", "name", "highway", "length",
            "maxspeed", "speed_kph", "imputed_speed_flag",
            "lanes", "lanes_est", "imputed_lanes_flag",
            "capacity_veh_per_hour", "service_capacity_vps",
            "storage_capacity_veh", "ff_time_sec"
        ] if c in edges.columns
    ]
    preview_path = processed_dir / "canonical_edges_enriched_preview.csv"
    edges[preview_cols].head(100).to_csv(preview_path, index=False)

    print(f"[OK] Saved enriched canonical edges to: {out_path}")
    print(f"[OK] Saved summary to: {summary_path}")
    print(f"[OK] Saved preview to: {preview_path}")


if __name__ == "__main__":
    main()