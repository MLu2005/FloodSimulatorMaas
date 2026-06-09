from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_METRICS = ROOT / "results/model1_flood_reference_roc/threshold_strategy_metrics.csv"
DEFAULT_OUTPUT_DIR = ROOT / "results/model1_flood_reference_roc"

STRATEGY_ORDER = ["80% recall", "90% recall", "95% recall", "Youden's J"]
SOURCE_LABELS = {
    "jrc_glofas": "JRC/GloFAS\n7 return-period maps",
    "liwo": "LIWO\n5 probability maps",
}


def fmt_cell(row: pd.Series) -> str:
    return (
        f"R={row['recall_mean']:.2f}\n"
        f"S={row['specificity_mean']:.2f}\n"
        f"Flag={row['roads_flagged_pct_mean']:.0%}"
    )


def aggregate(metrics: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        metrics.groupby(["source", "threshold_strategy"], sort=False)
        .agg(
            scenarios_n=("scenario", "nunique"),
            threshold_value_mean=("threshold_value", "mean"),
            recall_mean=("recall", "mean"),
            recall_min=("recall", "min"),
            recall_max=("recall", "max"),
            specificity_mean=("specificity", "mean"),
            specificity_min=("specificity", "min"),
            specificity_max=("specificity", "max"),
            precision_mean=("precision", "mean"),
            accuracy_mean=("accuracy", "mean"),
            f1_mean=("f1", "mean"),
            balanced_accuracy_mean=("balanced_accuracy", "mean"),
            roads_flagged_n_mean=("roads_flagged_n", "mean"),
            roads_flagged_pct_mean=("roads_flagged_pct", "mean"),
            TP_mean=("TP", "mean"),
            FP_mean=("FP", "mean"),
            FN_mean=("FN", "mean"),
            TN_mean=("TN", "mean"),
            main_issue=("main_issue", "first"),
        )
        .reset_index()
    )
    grouped["threshold_strategy"] = pd.Categorical(grouped["threshold_strategy"], STRATEGY_ORDER, ordered=True)
    return grouped.sort_values(["source", "threshold_strategy"]).reset_index(drop=True)


def plot_matrix(agg: pd.DataFrame, output: Path) -> None:
    sources = list(agg["source"].drop_duplicates())
    cell_text = []
    for source in sources:
        row = []
        source_df = agg[agg["source"] == source].set_index("threshold_strategy")
        for strategy in STRATEGY_ORDER:
            row.append(fmt_cell(source_df.loc[strategy]))
        cell_text.append(row)

    fig, ax = plt.subplots(figsize=(12, 3.2), constrained_layout=True)
    ax.axis("off")
    ax.set_title("Aggregate Threshold Strategy Matrix for Static Linear Susceptibility Screening", fontsize=13, pad=10)

    table = ax.table(
        cellText=cell_text,
        rowLabels=[SOURCE_LABELS.get(source, source) for source in sources],
        colLabels=STRATEGY_ORDER,
        loc="center",
        cellLoc="center",
        rowLoc="center",
        colLoc="center",
        colWidths=[0.18, 0.18, 0.18, 0.18],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1.0, 2.5)

    for (r, c), cell in table.get_celld().items():
        cell.set_edgecolor("#d0d0d0")
        if r == 0:
            cell.set_facecolor("#f0f3f6")
            cell.set_text_props(weight="bold")
        elif c == -1:
            cell.set_facecolor("#f0f3f6")
            cell.set_text_props(weight="bold")
        else:
            strategy = STRATEGY_ORDER[c]
            if strategy == "80% recall":
                cell.set_facecolor("#edf8e9")
            elif strategy == "90% recall":
                cell.set_facecolor("#e8f4ff")
            elif strategy == "95% recall":
                cell.set_facecolor("#fff3e0")
            else:
                cell.set_facecolor("#f7f7f7")

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a compact aggregate threshold-strategy matrix.")
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    metrics = pd.read_csv(args.metrics)
    agg = aggregate(metrics)

    csv_path = args.output_dir / "aggregate_threshold_strategy_metrics.csv"
    png_path = args.output_dir / "aggregate_threshold_strategy_matrix.png"
    agg.to_csv(csv_path, index=False)
    plot_matrix(agg, png_path)

    print(f"Saved aggregate threshold metrics to {csv_path}")
    print(f"Saved aggregate threshold matrix to {png_path}")


if __name__ == "__main__":
    main()
