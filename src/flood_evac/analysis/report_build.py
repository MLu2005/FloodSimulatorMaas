"""Reproducible build of report figures + tables from results/.

Run: python -m flood_evac.analysis.report_build --results results --out report/figures
RQ owners add builders by appending to BUILDERS following build_clearance_by_scenario.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from flood_evac.analysis import load, plots, stats, tables, zone_risk


# writer: Omar
def build_clearance_by_scenario(results_dir: Path, out_dir: Path) -> None:
    """Demo/baseline artifact: mean clearance time per scenario with 95% CI."""
    df = load.collect_runs(results_dir)
    if df.empty:
        return
    summary = stats.summarize_groups(df, ["scenario"], "clearance_time")
    fig = plots.bar_with_ci(summary, x="scenario", ylabel="Clearance time (ticks)")
    plots.save_fig(fig, out_dir / "clearance_by_scenario")
    table = summary[["scenario", "mean", "ci_lo", "ci_hi", "n"]].round(1)
    tables.to_latex_booktabs(
        table,
        caption="Mean network clearance time by scenario (95\\% CI).",
        label="tab:clearance_by_scenario",
        path=out_dir / "clearance_by_scenario.tex",
    )


# Each RQ owner appends their builder here -> one command rebuilds everything.
BUILDERS = [build_clearance_by_scenario, zone_risk.build_zone_risk_artifacts]


# writer: Omar
def build_report_artifacts(results_dir: Path | str, out_dir: Path | str) -> Path:
    results_dir = Path(results_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plots.set_style()
    for builder in BUILDERS:
        builder(results_dir, out_dir)
    return out_dir


# writer: Omar
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m flood_evac.analysis.report_build",
        description="Rebuild report figures and tables from results/.",
    )
    parser.add_argument("--results", default="results", help="Results directory")
    parser.add_argument("--out", default="report/figures", help="Output directory")
    args = parser.parse_args(argv)
    out = build_report_artifacts(args.results, args.out)
    print(f"Artifacts written to {out}")


if __name__ == "__main__":
    main()
