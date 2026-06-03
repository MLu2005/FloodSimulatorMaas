"""Load run folders written by output/csv_writer.py into tidy DataFrames.

Reads the frozen schema (summary.csv, snapshots.csv, agents.csv, meta.json),
so it works on any run produced by the engine regardless of variant.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

# name -> path inside meta.json["config"]. None segment tolerated mid-path.
PARAM_PATHS: dict[str, tuple[str, ...]] = {
    "routing_strategy": ("routing", "strategy"),
    "compliance_rate": ("behavior", "compliance_rate"),
    "information_access": ("behavior", "information_access"),
    "local_knowledge_baseline": ("behavior", "local_knowledge_baseline"),
    "departure_delay_distribution": ("behavior", "departure_delay_distribution"),
    "severity_level": ("hazard", "stochastic", "severity_level"),
}

_NUMERIC_SUMMARY = (
    "clearance_time", "total_evacuated", "total_trapped",
    "mean_travel_time", "num_ticks", "seed",
)


def discover_runs(results_dir: Path | str) -> list[Path]:
    """Every folder at any depth under results_dir that holds a summary.csv.

    Recursive: real suites nest runs under results/<suite>/<run>/.
    """
    results_dir = Path(results_dir)
    return sorted(p.parent for p in results_dir.rglob("summary.csv"))


def load_summary(run_dir: Path | str) -> dict:
    df = pd.read_csv(Path(run_dir) / "summary.csv")
    return df.iloc[0].to_dict()


def load_snapshots(run_dir: Path | str) -> pd.DataFrame:
    return pd.read_csv(Path(run_dir) / "snapshots.csv")


def load_agents(run_dir: Path | str) -> pd.DataFrame:
    return pd.read_csv(Path(run_dir) / "agents.csv")


def load_meta(run_dir: Path | str) -> dict:
    path = Path(run_dir) / "meta.json"
    return json.loads(path.read_text()) if path.exists() else {}


# columns the index.csv adds that summary.csv lacks (experiment grouping)
_INDEX_META_COLS = ("experiment_id", "variant", "params_json")


def load_index(results_dir: Path | str) -> pd.DataFrame | None:
    """The suite-level index.csv if present, else None.

    Carries experiment_id/variant/params_json that summary.csv does not.
    """
    path = Path(results_dir) / "index.csv"
    return pd.read_csv(path) if path.exists() else None


def _dig(config: dict, path: tuple[str, ...]):
    cur = config
    for key in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
        if cur is None:
            return None
    return cur


def collect_runs(
    results_dir: Path | str,
    params: list[str] | None = None,
) -> pd.DataFrame:
    """One row per run: summary fields + config params extracted from meta.json."""
    params = params or list(PARAM_PATHS)
    rows: list[dict] = []
    for run_dir in discover_runs(results_dir):
        row = dict(load_summary(run_dir))
        row["run_dir"] = str(run_dir)
        config = load_meta(run_dir).get("config", {})
        for name in params:
            if name in PARAM_PATHS:
                row[name] = _dig(config, PARAM_PATHS[name])
        rows.append(row)
    df = pd.DataFrame(rows)
    for col in _NUMERIC_SUMMARY:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    # censor flag: NaN clearance means the run did not fully clear in the
    # sim horizon. Keep the run, but mark it so means are not silently taken
    # over survivors only.
    if "clearance_time" in df.columns:
        df["cleared"] = df["clearance_time"].notna()
    # pull experiment grouping from index.csv (lost otherwise). One physical
    # run with identical config can belong to several experiments, so it shows
    # up under one config_hash with several index rows. Merge long-form: keep
    # one output row per (run x experiment) so no membership is dropped.
    # Within one experiment config_hash is unique, so filtering an experiment
    # gives one row per run, no double counting.
    index = load_index(results_dir)
    if index is not None and "config_hash" in df.columns \
            and "config_hash" in index.columns:
        meta_cols = [c for c in _INDEX_META_COLS if c in index.columns]
        if meta_cols:
            keep = index[["config_hash", *meta_cols]]
            df = df.merge(keep, on="config_hash", how="left")
    return df
