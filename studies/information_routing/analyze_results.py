# Written by Kristupas
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS_DIR = ROOT / "results/information_routing_agents1000_v8"
DEFAULT_OUT_DIR = ROOT / "results/information_routing_agents1000_v8_analysis"
DEFAULT_EXPERIMENT = Path(__file__).with_name("experiment.yaml")

GROUP_KEYS = ["routing_strategy", "information_access", "local_knowledge_baseline"]
METRICS = ["mean_travel_time_sec", "clearance_tick", "trapped_share_pct"]
SUMMARY_COLUMNS = [
    *GROUP_KEYS,
    "runs",
    "cleared_runs",
    "censored_runs",
    "nonterminal_agents",
    "mean_travel_time_sec",
    "clearance_tick",
    "trapped_share_pct",
]
RUN_COLUMNS = [
    "experiment_id",
    "variant",
    "routing_strategy",
    "information_access",
    "local_knowledge_baseline",
    "seed",
    "agents",
    "evacuated",
    "trapped",
    "cleared",
    "clearance_tick",
    "mean_travel_time_sec",
    "trapped_share_pct",
    "nonterminal_agents",
    "config_hash",
    "run_dir",
]


# check the run and write one table
def read_csv_row(path: Path) -> dict:
    with path.open(newline="", encoding="utf-8") as handle:
        return next(csv.DictReader(handle))


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def to_float(value) -> float | None:
    if value in (None, ""):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(out) else out


def to_int(value) -> int | None:
    value = to_float(value)
    return None if value is None else int(value)


def dig(data: dict, *keys: str):
    cur = data
    for key in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
    return cur


def read_index(results_dir: Path) -> dict[str, dict]:
    path = results_dir / "index.csv"
    if not path.exists():
        return {}

    rows_by_hash = {}
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            config_hash = row.get("config_hash", "")
            rows_by_hash[config_hash] = row
    return rows_by_hash


def count_agents(path: Path) -> int:
    if not path.exists():
        return 0

    count = 0
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for _row in reader:
            count += 1
    return count


def collect_runs(results_dir: Path) -> list[dict]:
    index = read_index(results_dir)
    runs = []

    # each run folder has a simulator summary and a meta file
    for summary_path in sorted(results_dir.rglob("summary.csv")):
        run_dir = summary_path.parent
        summary = read_csv_row(summary_path)
        meta = read_json(run_dir / "meta.json")
        config = meta.get("config", {})
        index_row = index.get(summary.get("config_hash", ""), {})
        params = json.loads(index_row.get("params_json") or "{}")

        total_evacuated = to_int(summary.get("total_evacuated")) or 0
        total_trapped = to_int(summary.get("total_trapped")) or 0
        agent_count = count_agents(run_dir / "agents.csv") or total_evacuated + total_trapped
        nonterminal = max(0, agent_count - total_evacuated - total_trapped)
        clearance_tick = to_int(summary.get("clearance_time"))
        if clearance_tick is None and nonterminal == 0:
            num_ticks = to_int(summary.get("num_ticks"))
            if num_ticks is not None and num_ticks > 0:
                clearance_tick = num_ticks - 1

        runs.append({
            "experiment_id": index_row.get("experiment_id", ""),
            "variant": params.get("variant", index_row.get("variant", "")),
            "routing_strategy": params.get("routing_strategy", dig(config, "routing", "strategy")),
            "information_access": float(params.get("information_access", dig(config, "behavior", "information_access"))),
            "local_knowledge_baseline": float(params.get(
                "local_knowledge_baseline",
                dig(config, "behavior", "local_knowledge_baseline"),
            )),
            "seed": to_int(summary.get("seed")),
            "agents": agent_count,
            "evacuated": total_evacuated,
            "trapped": total_trapped,
            "cleared": clearance_tick is not None,
            "clearance_tick": clearance_tick,
            "mean_travel_time_sec": to_float(summary.get("mean_travel_time")),
            "trapped_share_pct": 100.0 * total_trapped / agent_count if agent_count else None,
            "nonterminal_agents": nonterminal,
            "config_hash": summary.get("config_hash", ""),
            "run_dir": str(run_dir),
        })
    return runs


def mean(values: list[float | None]) -> float | None:
    clean_values = []
    for value in values:
        if value is not None:
            clean_values.append(float(value))

    if not clean_values:
        return None
    return statistics.mean(clean_values)


def summarize(runs: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for run in runs:
        key = (
            run["routing_strategy"],
            run["information_access"],
            run["local_knowledge_baseline"],
        )
        groups[key].append(run)

    rows = []
    for key, group in sorted(groups.items()):
        cleared = []
        nonterminal_agents = 0
        mean_travel_values = []
        clearance_values = []
        trapped_values = []

        for run in group:
            nonterminal_agents += run["nonterminal_agents"]
            mean_travel_values.append(run["mean_travel_time_sec"])
            trapped_values.append(run["trapped_share_pct"])
            if run["cleared"]:
                cleared.append(run)
                clearance_values.append(run["clearance_tick"])

        rows.append({
            "routing_strategy": key[0],
            "information_access": key[1],
            "local_knowledge_baseline": key[2],
            "runs": len(group),
            "cleared_runs": len(cleared),
            "censored_runs": len(group) - len(cleared),
            "nonterminal_agents": nonterminal_agents,
            "mean_travel_time_sec": mean(mean_travel_values),
            "clearance_tick": mean(clearance_values),
            "trapped_share_pct": mean(trapped_values),
        })
    return rows


def expected_groups(experiment_path: Path) -> dict[tuple, int]:
    data = yaml.safe_load(experiment_path.read_text(encoding="utf-8"))
    seeds = int(data.get("num_seeds", 1))
    expected = {}
    for experiment in data.get("experiments", []):
        for override in experiment.get("overrides", []):
            params = override.get("params", {})
            key = (
                params.get("routing_strategy"),
                float(params.get("information_access")),
                float(params.get("local_knowledge_baseline")),
            )
            expected[key] = seeds
    return expected


def quality_issues(runs: list[dict], groups: list[dict], experiment_path: Path) -> list[str]:
    issues = []
    if not runs:
        return ["no_runs_found"]

    # strict mode only passes when every planned condition has all seeds
    observed = {}
    for row in groups:
        key = (
            row["routing_strategy"],
            row["information_access"],
            row["local_knowledge_baseline"],
        )
        observed[key] = row["runs"]

    for key, expected_count in expected_groups(experiment_path).items():
        if observed.get(key, 0) != expected_count:
            issues.append(f"incomplete_group={key}")

    censored = 0
    nonterminal = 0
    for row in groups:
        censored += row["censored_runs"]
        nonterminal += row["nonterminal_agents"]

    if censored:
        issues.append(f"censored_runs={censored}")
    if nonterminal:
        issues.append(f"nonterminal_agents={nonterminal}")
    return issues


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_run_csv(path: Path, runs: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RUN_COLUMNS)
        writer.writeheader()
        for run in sorted(runs, key=lambda item: (
            item["routing_strategy"],
            item["information_access"],
            item["local_knowledge_baseline"],
            item["seed"],
        )):
            row = {}
            for column in RUN_COLUMNS:
                row[column] = run.get(column)
            writer.writerow(row)


def fmt(value) -> str:
    if value is None:
        return "NA"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def write_markdown(path: Path, rows: list[dict], issues: list[str], runs: list[dict]) -> None:
    status = "PASS"
    if issues:
        status = "CHECK"

    issue_text = "none"
    if issues:
        issue_text = ", ".join(issues)

    lines = [
        "# Information Routing Results",
        "",
        f"Status: {status}",
        f"Issues: {issue_text}",
        "",
        "| router | info | knowledge | runs | cleared | censored | nonterminal | mean travel sec | clearance tick | trapped pct |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for row in rows:
        row_values = []
        for column in SUMMARY_COLUMNS:
            row_values.append(fmt(row[column]))
        lines.append("| " + " | ".join(row_values) + " |")

    lines.extend([
        "",
        "## All Experiments",
        "",
        "| variant | seed | router | info | knowledge | agents | evacuated | trapped | clearance tick | mean travel sec | trapped pct |",
        "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for run in sorted(runs, key=lambda item: (
        item["routing_strategy"],
        item["information_access"],
        item["local_knowledge_baseline"],
        item["seed"],
    )):
        lines.append(
            "| "
            + " | ".join([
                str(run["variant"]),
                fmt(run["seed"]),
                str(run["routing_strategy"]),
                fmt(run["information_access"]),
                fmt(run["local_knowledge_baseline"]),
                fmt(run["agents"]),
                fmt(run["evacuated"]),
                fmt(run["trapped"]),
                fmt(run["clearance_tick"]),
                fmt(run["mean_travel_time_sec"]),
                fmt(run["trapped_share_pct"]),
            ])
            + " |"
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def print_table(rows: list[dict], issues: list[str]) -> None:
    total_runs = 0
    for row in rows:
        total_runs += row["runs"]

    status = "PASS"
    if issues:
        status = "CHECK"

    print(f"status={status} runs={total_runs} groups={len(rows)}")
    if issues:
        print("issues=" + ", ".join(issues))

    print("\t".join(SUMMARY_COLUMNS))
    for row in rows:
        row_values = []
        for column in SUMMARY_COLUMNS:
            row_values.append(fmt(row[column]))
        print("\t".join(row_values))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", default=str(DEFAULT_RESULTS_DIR))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument("--experiment", default=str(DEFAULT_EXPERIMENT))
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    out_dir = Path(args.out_dir)
    experiment_path = Path(args.experiment)
    if not results_dir.is_absolute():
        results_dir = ROOT / results_dir
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    if not experiment_path.is_absolute():
        experiment_path = ROOT / experiment_path

    runs = collect_runs(results_dir)
    rows = summarize(runs)
    issues = quality_issues(runs, rows, experiment_path)

    write_csv(out_dir / "summary.csv", rows)
    write_run_csv(out_dir / "all_experiments.csv", runs)
    write_markdown(out_dir / "summary.md", rows, issues, runs)
    print_table(rows, issues)
    if args.strict and issues:
        raise SystemExit("strict analysis failed: " + ", ".join(issues))

if __name__ == "__main__":
    main()
