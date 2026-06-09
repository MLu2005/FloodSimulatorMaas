# Main contributor: George K
"""Zone-risk analysis for CBS buurt-level evacuation outcomes.

The population-demand model aggregates one or more CBS buurten onto road
origin nodes. This module assigns agent outcomes back to buurten
proportionally using ``origin_node_to_buurt.parquet``.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from flood_evac.analysis import load, plots, tables

DEFAULT_MAPPING_PATH = Path(
    "data/models/model3_population_demand/origin_node_to_buurt.parquet"
)
DEFAULT_CBS_GPKG = Path(
    "data/cache/cbs_wijkenbuurten_2021/wijkenbuurten_2021_v3.gpkg"
)

_AGENT_COLUMNS = {"origin_node", "status", "travel_time_sec", "exposure_ticks"}
_MAPPING_COLUMNS = {"origin_node", "buurt_code", "buurt_name"}


def load_origin_node_to_buurt(path: Path | str = DEFAULT_MAPPING_PATH) -> pd.DataFrame:
    """Load and normalize the origin-node to buurt mapping."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        mapping = pd.read_csv(path)
    else:
        mapping = pd.read_parquet(path)

    missing = _MAPPING_COLUMNS - set(mapping.columns)
    if missing:
        raise ValueError(f"Mapping {path} missing columns: {sorted(missing)}")

    mapping = mapping.copy()
    mapping["origin_node"] = mapping["origin_node"].astype(int)
    if "origin_buurt_share" not in mapping.columns:
        if "allocation_weight" in mapping.columns:
            totals = mapping.groupby("origin_node")["allocation_weight"].transform("sum")
            mapping["origin_buurt_share"] = mapping["allocation_weight"] / totals
        else:
            counts = mapping.groupby("origin_node")["buurt_code"].transform("count")
            mapping["origin_buurt_share"] = 1.0 / counts
    mapping["origin_buurt_share"] = pd.to_numeric(
        mapping["origin_buurt_share"], errors="coerce"
    ).fillna(0.0)
    keep = [
        "origin_node",
        "buurt_code",
        "buurt_name",
        "origin_buurt_share",
        *[c for c in ("allocation_weight", "origin_total_weight") if c in mapping.columns],
    ]
    return mapping[keep]


def join_agents_to_buurten(
    agents: pd.DataFrame,
    mapping: pd.DataFrame,
) -> pd.DataFrame:
    """Join agent outcomes to CBS buurten with proportional node shares."""
    missing = _AGENT_COLUMNS - set(agents.columns)
    if missing:
        raise ValueError(f"agents.csv missing columns: {sorted(missing)}")

    agents = agents.copy()
    agents["origin_node"] = agents["origin_node"].astype(int)
    agents["travel_time_sec"] = pd.to_numeric(agents["travel_time_sec"], errors="coerce")
    agents["exposure_ticks"] = pd.to_numeric(agents["exposure_ticks"], errors="coerce").fillna(0.0)
    joined = agents.merge(mapping, on="origin_node", how="inner")
    joined["zone_agent_weight"] = joined["origin_buurt_share"].astype(float)
    joined["is_trapped"] = joined["status"].astype(str).str.upper().eq("TRAPPED")
    return joined


def summarize_run_zone_risk(
    agents: pd.DataFrame,
    mapping: pd.DataFrame,
    *,
    run_id: str | None = None,
    seed: int | None = None,
) -> pd.DataFrame:
    """Summarize one run by buurt."""
    joined = join_agents_to_buurten(agents, mapping)
    if joined.empty:
        return pd.DataFrame(columns=_RUN_ZONE_COLUMNS)

    rows = []
    for (buurt_code, buurt_name), group in joined.groupby(["buurt_code", "buurt_name"]):
        weights = group["zone_agent_weight"].to_numpy(dtype=float)
        travel = group["travel_time_sec"].to_numpy(dtype=float)
        exposure = group["exposure_ticks"].to_numpy(dtype=float)
        trapped = group["is_trapped"].to_numpy(dtype=float)
        travel_mask = np.isfinite(travel)
        travel_weight = weights[travel_mask].sum()
        agent_count = weights.sum()
        trapped_agents = float(np.dot(weights, trapped))
        rows.append({
            "run_id": run_id,
            "seed": seed,
            "buurt_code": buurt_code,
            "buurt_name": buurt_name,
            "agent_count": float(agent_count),
            "trapped_agents": trapped_agents,
            "trapped_rate_pct": 100.0 * trapped_agents / agent_count if agent_count else np.nan,
            "mean_travel_time_sec": (
                float(np.dot(weights[travel_mask], travel[travel_mask]) / travel_weight)
                if travel_weight else np.nan
            ),
            "mean_exposure_ticks": (
                float(np.dot(weights, exposure) / agent_count) if agent_count else np.nan
            ),
        })
    return pd.DataFrame(rows)


_RUN_ZONE_COLUMNS = [
    "run_id",
    "seed",
    "buurt_code",
    "buurt_name",
    "agent_count",
    "trapped_agents",
    "trapped_rate_pct",
    "mean_travel_time_sec",
    "mean_exposure_ticks",
]


def summarize_zone_risk_from_run_table(per_run: pd.DataFrame) -> pd.DataFrame:
    """Average per-buurt metrics across runs and rank highest-risk zones."""
    if per_run.empty:
        return pd.DataFrame(columns=[
            "risk_rank",
            "buurt_code",
            "buurt_name",
            "seed_count",
            "mean_agent_count",
            "total_agent_count",
            "trapped_agents",
            "trapped_rate_pct",
            "mean_travel_time_sec",
            "mean_exposure_ticks",
        ])

    grouped = per_run.groupby(["buurt_code", "buurt_name"], as_index=False).agg(
        seed_count=("run_id", "nunique"),
        mean_agent_count=("agent_count", "mean"),
        total_agent_count=("agent_count", "sum"),
        trapped_agents=("trapped_agents", "sum"),
        trapped_rate_pct=("trapped_rate_pct", "mean"),
        mean_travel_time_sec=("mean_travel_time_sec", "mean"),
        mean_exposure_ticks=("mean_exposure_ticks", "mean"),
    )
    grouped = grouped.sort_values(
        ["trapped_rate_pct", "mean_exposure_ticks", "mean_travel_time_sec", "total_agent_count"],
        ascending=[False, False, False, False],
        na_position="last",
    ).reset_index(drop=True)
    grouped.insert(0, "risk_rank", np.arange(1, len(grouped) + 1))
    return grouped


def summarize_zone_risk(
    results_dir: Path | str,
    mapping_path: Path | str = DEFAULT_MAPPING_PATH,
    *,
    experiment_id: str | None = None,
    variant: str | None = None,
    scenario: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load runs, assign agents to buurten, and return final and per-run tables."""
    mapping_path = Path(mapping_path)
    if not mapping_path.exists():
        return summarize_zone_risk_from_run_table(pd.DataFrame()), pd.DataFrame()

    mapping = load_origin_node_to_buurt(mapping_path)
    run_rows = _selected_run_rows(results_dir, experiment_id, variant, scenario)
    per_run_frames = []
    for row in run_rows:
        run_dir = Path(row["run_dir"])
        agents = load.load_agents(run_dir)
        per_run = summarize_run_zone_risk(
            agents,
            mapping,
            run_id=str(run_dir),
            seed=_optional_int(row.get("seed")),
        )
        if not per_run.empty:
            per_run_frames.append(per_run)

    if not per_run_frames:
        return summarize_zone_risk_from_run_table(pd.DataFrame()), pd.DataFrame()
    per_run = pd.concat(per_run_frames, ignore_index=True)
    return summarize_zone_risk_from_run_table(per_run), per_run


def concentration_metrics(
    zone_table: pd.DataFrame,
    *,
    metric: str = "trapped_agents",
    top_k: int = 5,
) -> dict[str, float | int | str]:
    """Return top-k share and Gini concentration for a zone burden metric."""
    if metric not in zone_table.columns:
        raise ValueError(f"Unknown concentration metric: {metric}")
    values = pd.to_numeric(zone_table[metric], errors="coerce").fillna(0.0)
    values = values.clip(lower=0.0).to_numpy(dtype=float)
    total = values.sum()
    if total <= 0:
        return {"metric": metric, "top_k": int(top_k), "top_k_share": 0.0, "gini": 0.0}
    values = np.sort(values)[::-1]
    top_share = float(values[:top_k].sum() / total)
    return {
        "metric": metric,
        "top_k": int(top_k),
        "top_k_share": top_share,
        "gini": _gini(values),
    }


def plot_zone_risk_map(
    zone_table: pd.DataFrame,
    metric: str,
    out_path: Path | str,
    *,
    cbs_gpkg: Path | str = DEFAULT_CBS_GPKG,
) -> Path:
    """Create a Maastricht buurt choropleth for one risk metric."""
    if zone_table.empty:
        raise ValueError("Cannot plot an empty zone-risk table")
    if metric not in zone_table.columns:
        raise ValueError(f"Unknown map metric: {metric}")

    zones = gpd.read_file(cbs_gpkg, layer="buurten")
    zones = zones[zones["gemeentenaam"].astype(str).eq("Maastricht")].copy()
    zones = zones[zones["water"].astype(str).str.upper().ne("JA")].copy()
    zones = zones.merge(zone_table, left_on="buurtcode", right_on="buurt_code", how="left")

    metric_styles = {
        "trapped_rate_pct": {
            "title": "Trapped-agent rate by origin zone",
            "legend": "Mean trapped-agent rate (%)",
            "definition": (
                "Trapped agents / all agents originating in each CBS buurt"
            ),
            "label_filter": lambda frame: frame[metric].fillna(0).gt(0),
            "label_offsets": [(0, 0)] * 5,
        },
        "mean_travel_time_sec": {
            "title": "Evacuation travel time by origin zone",
            "legend": "Mean travel time (seconds)",
            "definition": (
                "Travel time from departure to exit, among successfully evacuated agents only"
            ),
            "label_filter": lambda frame: frame[metric].notna(),
            "label_offsets": [
                (-22, 13),
                (-58, 4),
                (-50, -12),
                (42, -20),
                (35, -34),
            ],
        },
    }
    style = metric_styles.get(
        metric,
        {
            "title": metric.replace("_", " ").title(),
            "legend": metric.replace("_", " ").title(),
            "definition": "Mean zone value across simulation seeds",
            "label_filter": lambda frame: frame[metric].notna(),
            "label_offsets": [(0, 0)] * 5,
        },
    )
    seed_count = int(pd.to_numeric(zone_table["seed_count"], errors="coerce").max())

    plots.set_style()
    ax = zones.plot(
        column=metric,
        legend=True,
        cmap="YlOrRd",
        edgecolor="#555555",
        linewidth=0.35,
        missing_kwds={"color": "#eeeeee", "label": "No matched agents"},
        legend_kwds={"label": style["legend"], "shrink": 0.78},
        figsize=(7.2, 7.5),
    )
    ax.set_axis_off()
    ax.figure.suptitle(style["title"], fontsize=15, fontweight="bold", y=0.98)
    ax.set_title(
        f"Mean across {seed_count} severe stochastic-flood simulations\n"
        f"{style['definition']}",
        fontsize=9.5,
        color="#333333",
        pad=10,
    )

    label_zones = zones.loc[style["label_filter"](zones)].nlargest(5, metric)
    for rank, (_, zone) in enumerate(label_zones.iterrows()):
        point = zone.geometry.representative_point()
        value = float(zone[metric])
        value_label = f"{value:.1f}%" if metric == "trapped_rate_pct" else f"{value:.0f} s"
        offset = style["label_offsets"][rank]
        ax.annotate(
            f"{zone['buurt_name']}\n{value_label}",
            xy=(point.x, point.y),
            xytext=offset,
            textcoords="offset points",
            ha="center",
            va="center",
            fontsize=7,
            fontweight="bold",
            color="#111111",
            arrowprops=(
                {
                    "arrowstyle": "-",
                    "color": "#555555",
                    "linewidth": 0.6,
                }
                if offset != (0, 0)
                else None
            ),
            bbox={
                "boxstyle": "round,pad=0.18",
                "facecolor": "white",
                "edgecolor": "#555555",
                "linewidth": 0.4,
                "alpha": 0.82,
            },
        )

    ax.figure.text(
        0.5,
        0.015,
        "Origin zones: CBS buurten. Scenario: adaptive routing, hazard severity 0.25.",
        ha="center",
        fontsize=8,
        color="#444444",
    )
    return plots.save_fig(ax.figure, out_path)


def build_zone_risk_artifacts(
    results_dir: Path | str,
    out_dir: Path | str,
    *,
    mapping_path: Path | str = DEFAULT_MAPPING_PATH,
    cbs_gpkg: Path | str = DEFAULT_CBS_GPKG,
    top_k: int = 5,
    experiment_id: str | None = None,
    variant: str | None = None,
    scenario: str | None = None,
) -> Path | None:
    """Write Person B ranking table, concentration table, and risk maps."""
    out_dir = Path(out_dir)
    zone_table, per_run = summarize_zone_risk(
        results_dir,
        mapping_path,
        experiment_id=experiment_id,
        variant=variant,
        scenario=scenario,
    )
    if zone_table.empty:
        return None

    out_dir.mkdir(parents=True, exist_ok=True)
    zone_table.to_csv(out_dir / "zone_risk_ranking.csv", index=False)
    per_run.to_csv(out_dir / "zone_risk_by_run.csv", index=False)

    concentration = pd.DataFrame([
        concentration_metrics(zone_table, metric="trapped_agents", top_k=top_k),
        concentration_metrics(zone_table, metric="mean_travel_time_sec", top_k=top_k),
        concentration_metrics(zone_table, metric="mean_exposure_ticks", top_k=top_k),
    ])
    concentration.to_csv(out_dir / "zone_risk_concentration.csv", index=False)

    top = zone_table.head(10).copy()
    top["trapped_rate_pct"] = top["trapped_rate_pct"].round(1)
    top["mean_travel_time_sec"] = top["mean_travel_time_sec"].round(1)
    top["mean_exposure_ticks"] = top["mean_exposure_ticks"].round(1)
    tables.to_latex_booktabs(
        top[[
            "risk_rank",
            "buurt_name",
            "trapped_rate_pct",
            "mean_travel_time_sec",
            "mean_exposure_ticks",
            "mean_agent_count",
        ]],
        caption="Highest-risk Maastricht buurten by trapped rate.",
        label="tab:zone_risk_ranking",
        path=out_dir / "zone_risk_ranking.tex",
    )

    top_travel = zone_table.sort_values(
        "mean_travel_time_sec",
        ascending=False,
        na_position="last",
    ).head(10).copy()
    top_travel.to_csv(out_dir / "zone_risk_top_travel_time.csv", index=False)
    top_travel["trapped_rate_pct"] = top_travel["trapped_rate_pct"].round(1)
    top_travel["mean_travel_time_sec"] = top_travel["mean_travel_time_sec"].round(1)
    tables.to_latex_booktabs(
        top_travel[[
            "buurt_name",
            "mean_travel_time_sec",
            "trapped_rate_pct",
            "mean_agent_count",
            "seed_count",
        ]],
        caption="Maastricht buurten with highest mean evacuation travel time.",
        label="tab:zone_risk_top_travel_time",
        path=out_dir / "zone_risk_top_travel_time.tex",
    )

    cbs_gpkg = Path(cbs_gpkg)
    if cbs_gpkg.exists():
        plot_zone_risk_map(
            zone_table,
            "trapped_rate_pct",
            out_dir / "zone_risk_trapped_rate_pct",
            cbs_gpkg=cbs_gpkg,
        )
        plot_zone_risk_map(
            zone_table,
            "mean_travel_time_sec",
            out_dir / "zone_risk_mean_travel_time_sec",
            cbs_gpkg=cbs_gpkg,
        )
    return out_dir


def _selected_run_rows(
    results_dir: Path | str,
    experiment_id: str | None,
    variant: str | None,
    scenario: str | None,
) -> list[dict]:
    if any([experiment_id, variant, scenario]):
        df = load.collect_runs(results_dir)
        if experiment_id and "experiment_id" in df.columns:
            df = df[df["experiment_id"].astype(str).eq(experiment_id)]
        if variant and "variant" in df.columns:
            df = df[df["variant"].astype(str).eq(variant)]
        if scenario and "scenario" in df.columns:
            df = df[df["scenario"].astype(str).eq(scenario)]
        if df.empty:
            return []
        return df.drop_duplicates("run_dir").to_dict("records")

    return [{"run_dir": str(run_dir), "seed": load.load_summary(run_dir).get("seed")}
            for run_dir in load.discover_runs(results_dir)]


def _optional_int(value) -> int | None:
    try:
        if pd.isna(value):
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _gini(values: np.ndarray) -> float:
    values = np.sort(values.astype(float))
    if len(values) == 0:
        return 0.0
    total = values.sum()
    if total <= 0:
        return 0.0
    index = np.arange(1, len(values) + 1)
    return float((2 * np.dot(index, values) / (len(values) * total)) - ((len(values) + 1) / len(values)))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.analysis.zone_risk",
        description="Build Person B buurt-level risk ranking and maps.",
    )
    parser.add_argument("--results", default="results/local_agent_validation_suite")
    parser.add_argument("--out", default="report/figures")
    parser.add_argument("--mapping", default=str(DEFAULT_MAPPING_PATH))
    parser.add_argument("--cbs-gpkg", default=str(DEFAULT_CBS_GPKG))
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--experiment-id", default=None)
    parser.add_argument("--variant", default=None)
    parser.add_argument("--scenario", default=None)
    args = parser.parse_args(argv)

    out = build_zone_risk_artifacts(
        args.results,
        args.out,
        mapping_path=args.mapping,
        cbs_gpkg=args.cbs_gpkg,
        top_k=args.top_k,
        experiment_id=args.experiment_id,
        variant=args.variant,
        scenario=args.scenario,
    )
    if out is None:
        print("No zone-risk artifacts written; no matching agent origins found.")
    else:
        print(f"Zone-risk artifacts written to {out}")


if __name__ == "__main__":
    main()
