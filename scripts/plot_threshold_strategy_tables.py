from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_METRICS = ROOT / "results/model1_flood_reference_roc/threshold_strategy_metrics.csv"
DEFAULT_OUTPUT_DIR = ROOT / "results/model1_flood_reference_roc/threshold_strategy_tables"

COLUMN_LABELS = [
    "Threshold strategy",
    "Recall",
    "Specificity",
    "Precision",
    "Accuracy",
    "Roads flagged",
    "Main issue",
]


def pct(value: float) -> str:
    return f"{float(value):.1%}"


def metric(value: float) -> str:
    return f"{float(value):.3f}"


def safe_name(value: object) -> str:
    return "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in str(value))


def display_title(source: str, scenario: str, depth_threshold_m: float) -> str:
    return f"{source} / {scenario} / flood label: edge depth > {depth_threshold_m:g} m"


def table_rows(group: pd.DataFrame) -> list[list[str]]:
    rows = []
    for row in group.itertuples(index=False):
        rows.append(
            [
                str(row.threshold_strategy),
                metric(row.recall),
                metric(row.specificity),
                metric(row.precision),
                metric(row.accuracy),
                f"{int(row.roads_flagged_n)} ({pct(row.roads_flagged_pct)})",
                str(row.main_issue),
            ]
        )
    return rows


def plot_table(group: pd.DataFrame, output: Path) -> None:
    first = group.iloc[0]
    title = display_title(str(first.source), str(first.scenario), float(first.depth_threshold_m))
    rows = table_rows(group)

    fig, ax = plt.subplots(figsize=(13.5, 2.7), constrained_layout=True)
    ax.axis("off")
    ax.set_title(title, fontsize=13, pad=10)

    table = ax.table(
        cellText=rows,
        colLabels=COLUMN_LABELS,
        loc="center",
        cellLoc="left",
        colLoc="left",
        colWidths=[0.15, 0.08, 0.10, 0.09, 0.08, 0.13, 0.25],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1.0, 1.45)

    for (r, c), cell in table.get_celld().items():
        cell.set_edgecolor("#d0d0d0")
        if r == 0:
            cell.set_facecolor("#f0f3f6")
            cell.set_text_props(weight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#f8fafc")
        else:
            cell.set_facecolor("#ffffff")

        if c in {1, 2, 3, 4, 5} and r > 0:
            cell.set_text_props(ha="right")

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render threshold-strategy metrics as table figures.")
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    df = pd.read_csv(args.metrics)
    required = {"source", "scenario", "depth_threshold_m", "threshold_strategy"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{args.metrics} is missing columns: {sorted(missing)}")

    for (source, scenario, depth_threshold), group in df.groupby(["source", "scenario", "depth_threshold_m"], sort=True):
        output = args.output_dir / f"threshold_table_{safe_name(source)}_{safe_name(scenario)}_depth_gt_{safe_name(depth_threshold)}m.png"
        plot_table(group, output)
        print(f"Saved threshold table figure to {output}")


if __name__ == "__main__":
    main()
