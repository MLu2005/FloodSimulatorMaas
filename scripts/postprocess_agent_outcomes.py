"""Create origin and behavior outcome summaries from simulation agents.csv files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
import yaml


TERMINAL_STATUSES = ("EVACUATED", "TRAPPED")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=Path("results/research_question_suite"))
    parser.add_argument(
        "--population-nodes",
        type=Path,
        default=Path("data/models/model3_population_demand/maastricht_population_origin_nodes.parquet"),
    )
    args = parser.parse_args()

    records = _load_run_records(args.results_dir)
    if not records:
        raise FileNotFoundError(f"No agents.csv files found under {args.results_dir}")

    zone_lookup = _load_zone_lookup(args.population_nodes)
    agent_cache: dict[Path, pd.DataFrame] = {}
    all_origin = []
    all_behavior = []
    all_zone = []
    for run_dir, meta in records:
        if run_dir not in agent_cache:
            agent_cache[run_dir] = pd.read_csv(run_dir / "agents.csv")
        agents = agent_cache[run_dir]
        origin = _origin_outcomes(agents, meta)
        behavior = _behavior_outcomes(agents, meta)
        origin.to_csv(run_dir / "origin_outcomes.csv", index=False)
        behavior.to_csv(run_dir / "behavior_outcomes.csv", index=False)
        all_origin.append(origin)
        all_behavior.append(behavior)

        zone = _zone_outcomes(agents, meta, zone_lookup)
        if zone is not None:
            zone.to_csv(run_dir / "zone_outcomes.csv", index=False)
            all_zone.append(zone)

    pd.concat(all_origin, ignore_index=True).to_csv(
        args.results_dir / "origin_outcomes_all.csv",
        index=False,
    )
    pd.concat(all_behavior, ignore_index=True).to_csv(
        args.results_dir / "behavior_outcomes_all.csv",
        index=False,
    )
    if all_zone:
        pd.concat(all_zone, ignore_index=True).to_csv(
            args.results_dir / "zone_outcomes_all.csv",
            index=False,
        )

    print(
        f"[OK] processed {len(records)} run records "
        f"from {len(agent_cache)} unique run dirs under {args.results_dir}"
    )


def _read_meta(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    config = payload.get("config", {})
    params = _params_from_config(config)
    return {
        "scenario": payload.get("scenario_name", ""),
        "seed": payload.get("seed", ""),
        "config_hash": payload.get("config_hash", ""),
        "variant": params.get("variant", ""),
        "rq": params.get("rq", ""),
        "routing": params.get("routing", ""),
        "hazard_severity": params.get("hazard_severity", ""),
        "behavior": params.get("behavior", ""),
        "intervention": params.get("intervention", ""),
    }


def _load_run_records(results_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    path = results_dir / "rq_run_summary.csv"
    if not path.exists():
        return [
            (agents_path.parent, _read_meta(agents_path.parent / "meta.json"))
            for agents_path in sorted(results_dir.rglob("agents.csv"))
        ]
    rows = pd.read_csv(path)
    records = []
    for row in rows.itertuples(index=False):
        params = _parse_params(getattr(row, "params_json", ""))
        run_dir = Path(str(getattr(row, "run_dir", "")))
        if not (run_dir / "agents.csv").exists():
            continue
        meta = {
            "scenario": getattr(row, "scenario", ""),
            "seed": getattr(row, "seed", ""),
            "config_hash": getattr(row, "config_hash", ""),
            "variant": getattr(row, "variant", ""),
            "rq": params.get("rq", ""),
            "routing": params.get("routing", ""),
            "hazard_severity": params.get("hazard_severity", ""),
            "behavior": params.get("behavior", ""),
            "intervention": params.get("intervention", ""),
        }
        records.append((run_dir, meta))
    return records


def _parse_params(raw: str) -> dict[str, Any]:
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        try:
            payload = yaml.safe_load(raw)
        except yaml.YAMLError:
            return {}
    return payload if isinstance(payload, dict) else {}


def _params_from_config(config: dict[str, Any]) -> dict[str, Any]:
    # Experiment params are not currently stored separately in meta.json, so
    # infer the fields that are directly available from the patched config.
    routing = config.get("routing", {}).get("strategy", "")
    stochastic = config.get("hazard", {}).get("stochastic") or {}
    behavior = config.get("behavior", {})
    return {
        "routing": routing,
        "hazard_severity": stochastic.get("severity_level", 0.0),
        "behavior": behavior.get("mode", ""),
    }


def _base_columns(meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "scenario": meta.get("scenario", ""),
        "seed": meta.get("seed", ""),
        "config_hash": meta.get("config_hash", ""),
        "variant": meta.get("variant", ""),
        "rq": meta.get("rq", ""),
        "routing": meta.get("routing", ""),
        "hazard_severity": meta.get("hazard_severity", ""),
        "behavior": meta.get("behavior", ""),
        "intervention": meta.get("intervention", ""),
    }


def _origin_outcomes(agents: pd.DataFrame, meta: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for origin, group in agents.groupby("origin_node", dropna=False):
        rows.append(_summary_row(group, _base_columns(meta) | {"origin_node": int(origin)}))
    return pd.DataFrame(rows).sort_values(["trapped", "total_agents"], ascending=[False, False])


def _behavior_outcomes(agents: pd.DataFrame, meta: dict[str, Any]) -> pd.DataFrame:
    df = agents.copy()
    df["compliance_bin"] = _rate_bin(df["compliance_rate"])
    df["information_bin"] = _rate_bin(df["information_access"])
    df["rerouting_bin"] = _rate_bin(df["rerouting_willingness"])
    df["departure_delay_bin"] = _delay_bin(df["departure_delay"])
    group_cols = ["compliance_bin", "information_bin", "rerouting_bin", "departure_delay_bin"]
    rows = []
    for keys, group in df.groupby(group_cols, dropna=False):
        row = _base_columns(meta)
        row.update(dict(zip(group_cols, keys, strict=True)))
        rows.append(_summary_row(group, row))
    return pd.DataFrame(rows).sort_values(["trapped", "total_agents"], ascending=[False, False])


def _zone_outcomes(
    agents: pd.DataFrame,
    meta: dict[str, Any],
    zone_lookup: pd.DataFrame | None,
) -> pd.DataFrame | None:
    if zone_lookup is None:
        return None
    merged = agents.merge(zone_lookup, left_on="origin_node", right_on="node_id", how="inner")
    if merged.empty:
        return None
    rows = []
    for zone_codes, group in merged.groupby("zone_codes", dropna=False):
        row = _base_columns(meta)
        row["zone_codes"] = zone_codes
        row["zone_names"] = group["zone_names"].iloc[0]
        rows.append(_summary_row(group, row))
    return pd.DataFrame(rows).sort_values(["trapped", "total_agents"], ascending=[False, False])


def _summary_row(group: pd.DataFrame, base: dict[str, Any]) -> dict[str, Any]:
    evacuated = group["status"].eq("EVACUATED")
    trapped = group["status"].eq("TRAPPED")
    terminal = group["status"].isin(TERMINAL_STATUSES)
    row = dict(base)
    row.update({
        "total_agents": int(len(group)),
        "evacuated": int(evacuated.sum()),
        "trapped": int(trapped.sum()),
        "nonterminal": int((~terminal).sum()),
        "evacuated_rate": round(float(evacuated.mean()), 6) if len(group) else 0.0,
        "trapped_rate": round(float(trapped.mean()), 6) if len(group) else 0.0,
        "mean_travel_time_sec": _mean(group.loc[evacuated, "travel_time_sec"]),
        "mean_departure_delay_ticks": _mean(group["departure_delay"]),
        "mean_compliance": _mean(group["compliance_rate"]),
        "mean_information": _mean(group["information_access"]),
        "mean_rerouting_willingness": _mean(group["rerouting_willingness"]),
    })
    return row


def _mean(series: pd.Series) -> float | None:
    value = series.dropna().mean()
    if pd.isna(value):
        return None
    return round(float(value), 6)


def _rate_bin(series: pd.Series) -> pd.Series:
    return pd.cut(
        series,
        bins=[-0.001, 0.4, 0.7, 1.001],
        labels=["low", "medium", "high"],
        include_lowest=True,
    ).astype(str)


def _delay_bin(series: pd.Series) -> pd.Series:
    return pd.cut(
        series,
        bins=[-1, 0, 360, 1440, 10**9],
        labels=["none", "short", "validation_window", "long"],
        include_lowest=True,
    ).astype(str)


def _load_zone_lookup(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    df = pd.read_parquet(path, columns=["node_id", "zone_codes", "zone_names"])
    return df.drop_duplicates("node_id")


if __name__ == "__main__":
    main()
