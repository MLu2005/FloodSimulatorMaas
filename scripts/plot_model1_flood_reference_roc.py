from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LABELS = ROOT / "data/reference/flood_validation/all_edge_flood_labels.parquet"
DEFAULT_MODEL1_EDGES = ROOT / "data/models/model1_static_susceptibility/edges_static_susceptibility.parquet"
DEFAULT_OUTPUT_DIR = ROOT / "results/model1_flood_reference_roc"
DEFAULT_DEPTH_THRESHOLD_M = 0.0

THRESHOLD_STRATEGIES = (
    ("80% recall", 0.80, "misses some flooded roads"),
    ("90% recall", 0.90, "more false positives"),
    ("95% recall", 0.95, "over-flags many roads"),
)
YOUDEN_STRATEGY = ("Youden's J", "balanced but less conservative")

SCENARIO_LABELS = {
    "jrc_glofas": {
        "RP10": "RP10: 1-in-10-year flood depth",
        "RP20": "RP20: 1-in-20-year flood depth",
        "RP50": "RP50: 1-in-50-year flood depth",
        "RP75": "RP75: 1-in-75-year flood depth",
        "RP100": "RP100: 1-in-100-year flood depth",
        "RP200": "RP200: 1-in-200-year flood depth",
        "RP500": "RP500: 1-in-500-year flood depth",
    },
    "liwo": {
        "Kaart1": "Kaart1: grote kans, about 1-in-10-year",
        "Kaart2": "Kaart2: middelgrote kans, about 1-in-100-year",
        "Kaart3": "Kaart3: kleine kans, about 1-in-1,000-year",
        "Kaart4": "Kaart4: zeer kleine kans, about 1-in-10,000-year",
        "Kaart5": "Kaart5: extreem kleine kans, about 1-in-100,000-year",
    },
}

FAMILY_TITLES = {
    "jrc_glofas": "JRC/GloFAS Return-Period Flood Depths",
    "liwo": "LIWO Maximum-Depth Probability Maps",
}


def scenario_label(family: str, scenario: str) -> str:
    return SCENARIO_LABELS.get(family, {}).get(scenario, scenario)


def short_scenario_label(family: str, scenario: str) -> str:
    label = scenario_label(family, scenario)
    if family == "jrc_glofas":
        return label.replace(" flood depth", "")
    return label.replace(", about ", "\n")


def roc_curve_points(y_true: pd.Series, y_score: pd.Series) -> tuple[np.ndarray, np.ndarray, float | None]:
    truth = y_true.astype(int).to_numpy()
    score = y_score.astype(float).to_numpy()
    positives = int((truth == 1).sum())
    negatives = int((truth == 0).sum())
    if positives == 0 or negatives == 0:
        return np.array([]), np.array([]), None

    order = np.argsort(-score, kind="mergesort")
    truth_sorted = truth[order]
    score_sorted = score[order]

    distinct = np.where(np.diff(score_sorted))[0]
    threshold_idxs = np.r_[distinct, truth_sorted.size - 1]

    tps = np.cumsum(truth_sorted == 1)[threshold_idxs]
    fps = np.cumsum(truth_sorted == 0)[threshold_idxs]

    tpr = np.r_[0.0, tps / positives, 1.0]
    fpr = np.r_[0.0, fps / negatives, 1.0]
    if hasattr(np, "trapezoid"):
        auc = float(np.trapezoid(tpr, fpr))
    else:
        auc = float(np.trapz(tpr, fpr))
    return fpr, tpr, auc


def load_validation(labels_path: Path, model1_edges_path: Path) -> pd.DataFrame:
    labels = pd.read_parquet(labels_path)
    scores = pd.read_parquet(model1_edges_path, columns=["edge_id", "susceptibility_score"])
    merged = labels.merge(scores, on="edge_id", how="inner")
    if merged.empty:
        raise ValueError("No overlapping edge_id values between labels and Model 1 scores")
    merged["susceptibility_score"] = merged["susceptibility_score"].astype(float).clip(0.0, 1.0)
    merged["ref_flood"] = merged["ref_flood"].astype(int)
    return merged


def plot_family_curves(df: pd.DataFrame, family: str, output: Path) -> pd.DataFrame:
    family_df = df[df["ref_family"] == family].copy()
    rows = []
    fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
    for scenario, group in family_df.groupby("ref_scenario", sort=True):
        fpr, tpr, auc = roc_curve_points(group["ref_flood"], group["susceptibility_score"])
        if auc is None:
            continue
        rows.append(
            {
                "ref_family": family,
                "ref_scenario": scenario,
                "roc_auc": auc,
                "num_reference_positive": int(group["ref_flood"].sum()),
                "n": int(len(group)),
            }
        )
        ax.plot(fpr, tpr, linewidth=1.8, label=f"{scenario_label(family, scenario)}; AUC={auc:.3f}")

    ax.plot([0, 1], [0, 1], color="#777777", linestyle="--", linewidth=1.0, label="random")
    ax.set_title(f"Static Linear Susceptibility Score ROC vs {FAMILY_TITLES.get(family, family)}")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.grid(True, linewidth=0.4, alpha=0.4)
    ax.legend(loc="lower right", fontsize=7)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)
    return pd.DataFrame(rows)


def plot_auc_bars(metrics: pd.DataFrame, output: Path) -> None:
    plot_df = metrics.sort_values(["ref_family", "ref_scenario"]).copy()
    labels = [short_scenario_label(row.ref_family, row.ref_scenario) for row in plot_df.itertuples(index=False)]
    colors = ["#2f78c6" if family == "jrc_glofas" else "#2ca25f" for family in plot_df["ref_family"]]

    fig, ax = plt.subplots(figsize=(12, 6), constrained_layout=True)
    ax.bar(np.arange(len(plot_df)), plot_df["roc_auc"], color=colors)
    ax.axhline(0.5, color="#777777", linestyle="--", linewidth=1.0)
    ax.set_title("Static Linear Susceptibility Score ROC AUC by Flood Reference Scenario")
    ax.set_ylabel("ROC AUC")
    ax.set_ylim(0.0, 1.0)
    ax.set_xticks(np.arange(len(plot_df)))
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.grid(axis="y", linewidth=0.4, alpha=0.4)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    plt.close(fig)


def threshold_metrics_row(
    source: str,
    scenario: str,
    depth_threshold_m: float,
    strategy: str,
    threshold: float | None,
    y_true: pd.Series,
    y_score: pd.Series,
    main_issue: str,
) -> dict[str, object]:
    if threshold is None:
        return {
            "source": source,
            "scenario": scenario,
            "depth_threshold_m": depth_threshold_m,
            "threshold_strategy": strategy,
            "threshold_value": pd.NA,
            "recall": pd.NA,
            "specificity": pd.NA,
            "precision": pd.NA,
            "accuracy": pd.NA,
            "f1": pd.NA,
            "balanced_accuracy": pd.NA,
            "roads_flagged_n": pd.NA,
            "roads_flagged_pct": pd.NA,
            "TP": pd.NA,
            "FP": pd.NA,
            "FN": pd.NA,
            "TN": pd.NA,
            "main_issue": main_issue,
        }

    truth = y_true.astype(int)
    pred = (y_score.astype(float) >= float(threshold)).astype(int)
    cm = confusion_matrix(truth, pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    specificity = float(tn / (tn + fp)) if (tn + fp) else 0.0
    roads_flagged = int(pred.sum())

    return {
        "source": source,
        "scenario": scenario,
        "depth_threshold_m": depth_threshold_m,
        "threshold_strategy": strategy,
        "threshold_value": float(threshold),
        "recall": float(recall_score(truth, pred, zero_division=0)),
        "specificity": specificity,
        "precision": float(precision_score(truth, pred, zero_division=0)),
        "accuracy": float(accuracy_score(truth, pred)),
        "f1": float(f1_score(truth, pred, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, pred)),
        "roads_flagged_n": roads_flagged,
        "roads_flagged_pct": float(roads_flagged / len(pred)) if len(pred) else 0.0,
        "TP": int(tp),
        "FP": int(fp),
        "FN": int(fn),
        "TN": int(tn),
        "main_issue": main_issue,
    }


def evaluate_thresholds(y_true: pd.Series, y_score: pd.Series) -> pd.DataFrame:
    truth = y_true.astype(int).to_numpy()
    score = y_score.astype(float).to_numpy()
    valid = np.isfinite(score)
    truth = truth[valid]
    score = score[valid]
    if truth.size == 0:
        return pd.DataFrame(columns=["threshold", "recall", "specificity", "youden_j"])

    positives = int((truth == 1).sum())
    negatives = int((truth == 0).sum())
    order = np.argsort(-score, kind="mergesort")
    sorted_truth = truth[order]
    sorted_score = score[order]

    distinct = np.where(np.diff(sorted_score))[0]
    threshold_idxs = np.r_[distinct, sorted_truth.size - 1]
    thresholds = sorted_score[threshold_idxs]
    tp = np.cumsum(sorted_truth == 1)[threshold_idxs].astype(float)
    fp = np.cumsum(sorted_truth == 0)[threshold_idxs].astype(float)

    recall = tp / positives if positives else np.zeros_like(tp)
    specificity = (negatives - fp) / negatives if negatives else np.zeros_like(fp)
    return pd.DataFrame(
        {
            "threshold": thresholds.astype(float),
            "recall": recall.astype(float),
            "specificity": specificity.astype(float),
            "youden_j": (recall + specificity - 1.0).astype(float),
        }
    )


def select_recall_threshold(candidates: pd.DataFrame, target_recall: float) -> float | None:
    eligible = candidates[candidates["recall"] >= target_recall].copy()
    if eligible.empty:
        return None
    eligible = eligible.sort_values(["specificity", "threshold"], ascending=[False, False])
    return float(eligible.iloc[0]["threshold"])


def select_youden_threshold(candidates: pd.DataFrame) -> float | None:
    if candidates.empty:
        return None
    ranked = candidates.sort_values(["youden_j", "specificity", "threshold"], ascending=[False, False, False])
    return float(ranked.iloc[0]["threshold"])


def build_threshold_strategy_metrics(
    df: pd.DataFrame,
    depth_threshold_m: float,
) -> pd.DataFrame:
    rows = []
    for (source, scenario), group in df.groupby(["ref_family", "ref_scenario"], sort=True):
        y_true = group["ref_flood"].astype(int)
        y_score = group["susceptibility_score"].astype(float).clip(0.0, 1.0)
        candidates = evaluate_thresholds(y_true, y_score)

        if y_true.sum() == 0 or candidates.empty:
            for strategy, _, issue in THRESHOLD_STRATEGIES:
                rows.append(
                    threshold_metrics_row(source, scenario, depth_threshold_m, strategy, None, y_true, y_score, f"{issue}; warning: no positive reference labels")
                )
            rows.append(
                threshold_metrics_row(
                    source,
                    scenario,
                    depth_threshold_m,
                    YOUDEN_STRATEGY[0],
                    None,
                    y_true,
                    y_score,
                    f"{YOUDEN_STRATEGY[1]}; warning: no positive reference labels",
                )
            )
            continue

        for strategy, target_recall, issue in THRESHOLD_STRATEGIES:
            threshold = select_recall_threshold(candidates, target_recall)
            main_issue = issue if threshold is not None else f"{issue}; warning: recall target not reached"
            rows.append(threshold_metrics_row(source, scenario, depth_threshold_m, strategy, threshold, y_true, y_score, main_issue))

        youden_threshold = select_youden_threshold(candidates)
        rows.append(
            threshold_metrics_row(
                source,
                scenario,
                depth_threshold_m,
                YOUDEN_STRATEGY[0],
                youden_threshold,
                y_true,
                y_score,
                YOUDEN_STRATEGY[1],
            )
        )
    return pd.DataFrame(rows)


def _format_pct(value: object) -> str:
    if pd.isna(value):
        return "NA"
    return f"{float(value):.1%}"


def _format_metric(value: object) -> str:
    if pd.isna(value):
        return "NA"
    return f"{float(value):.3f}"


def print_threshold_markdown_tables(metrics: pd.DataFrame) -> None:
    for (source, scenario, depth_threshold), group in metrics.groupby(["source", "scenario", "depth_threshold_m"], sort=True):
        print()
        print(f"### {source} / {scenario} / depth threshold > {depth_threshold:g} m")
        print()
        print("| Threshold strategy | Recall | Specificity | Precision | Accuracy | Roads flagged | Main issue |")
        print("| ------------------ | -----: | ----------: | --------: | -------: | ------------: | ---------- |")
        for row in group.itertuples(index=False):
            roads_flagged = "NA" if pd.isna(row.roads_flagged_n) else f"{int(row.roads_flagged_n)} ({_format_pct(row.roads_flagged_pct)})"
            print(
                f"| {row.threshold_strategy} | {_format_metric(row.recall)} | {_format_metric(row.specificity)} | "
                f"{_format_metric(row.precision)} | {_format_metric(row.accuracy)} | {roads_flagged} | {row.main_issue} |"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot ROC curves for Model 1 susceptibility against flood reference labels.")
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--model1-edges", type=Path, default=DEFAULT_MODEL1_EDGES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--depth-threshold-m", type=float, default=DEFAULT_DEPTH_THRESHOLD_M)
    args = parser.parse_args()

    df = load_validation(args.labels, args.model1_edges)
    metric_tables = []
    for family in ("jrc_glofas", "liwo"):
        output = args.output_dir / f"model1_susceptibility_roc_{family}.png"
        metric_tables.append(plot_family_curves(df, family, output))
        print(f"Saved ROC plot to {output}")

    metrics = pd.concat(metric_tables, ignore_index=True)
    metrics_output = args.output_dir / "model1_susceptibility_roc_auc_from_curves.csv"
    metrics.to_csv(metrics_output, index=False)
    print(f"Saved ROC AUC table to {metrics_output}")

    bar_output = args.output_dir / "model1_susceptibility_roc_auc_by_scenario.png"
    plot_auc_bars(metrics, bar_output)
    print(f"Saved ROC AUC bar chart to {bar_output}")

    threshold_metrics = build_threshold_strategy_metrics(df, args.depth_threshold_m)
    threshold_output = args.output_dir / "threshold_strategy_metrics.csv"
    threshold_metrics.to_csv(threshold_output, index=False)
    print(f"Saved threshold strategy metrics to {threshold_output}")
    print_threshold_markdown_tables(threshold_metrics)


if __name__ == "__main__":
    main()
