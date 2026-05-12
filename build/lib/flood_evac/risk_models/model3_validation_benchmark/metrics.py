from __future__ import annotations

import math

import pandas as pd


def binary_classification_metrics(
    y_true: pd.Series,
    y_score: pd.Series,
    threshold: float,
) -> dict[str, float | int | None]:
    truth = y_true.astype(int)
    pred = (y_score.astype(float) >= threshold).astype(int)

    tp = int(((truth == 1) & (pred == 1)).sum())
    fp = int(((truth == 0) & (pred == 1)).sum())
    fn = int(((truth == 1) & (pred == 0)).sum())
    tn = int(((truth == 0) & (pred == 0)).sum())

    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    f1 = _safe_div(2 * precision * recall, precision + recall) if precision is not None and recall is not None else None
    iou = _safe_div(tp, tp + fp + fn)
    accuracy = _safe_div(tp + tn, tp + fp + fn + tn)

    return {
        "threshold": float(threshold),
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "iou": iou,
        "accuracy": accuracy,
    }


def roc_auc_score(y_true: pd.Series, y_score: pd.Series) -> float | None:
    truth = y_true.astype(int).tolist()
    scores = y_score.astype(float).tolist()
    positives = sum(1 for v in truth if v == 1)
    negatives = sum(1 for v in truth if v == 0)
    if positives == 0 or negatives == 0:
        return None

    pairs = sorted(zip(scores, truth), key=lambda item: item[0])
    rank_sum_pos = 0.0
    rank = 1
    idx = 0
    while idx < len(pairs):
        j = idx + 1
        while j < len(pairs) and pairs[j][0] == pairs[idx][0]:
            j += 1
        avg_rank = (rank + rank + (j - idx) - 1) / 2.0
        for _, label in pairs[idx:j]:
            if label == 1:
                rank_sum_pos += avg_rank
        rank += j - idx
        idx = j

    return (rank_sum_pos - positives * (positives + 1) / 2.0) / (positives * negatives)


def spearman_correlation(a: pd.Series, b: pd.Series) -> float | None:
    if len(a) < 2:
        return None
    a_rank = a.astype(float).rank(method="average")
    b_rank = b.astype(float).rank(method="average")
    corr = a_rank.corr(b_rank)
    if corr is None or math.isnan(float(corr)):
        return None
    return float(corr)


def top_k_overlap(y_true: pd.Series, y_score: pd.Series, fractions: tuple[float, ...]) -> dict[str, dict[str, float | int | None]]:
    df = pd.DataFrame({"truth": y_true.astype(int), "score": y_score.astype(float)})
    total_positive = int(df["truth"].sum())
    out: dict[str, dict[str, float | int | None]] = {}
    for fraction in fractions:
        k = max(1, int(math.ceil(len(df) * fraction)))
        top = df.sort_values("score", ascending=False).head(k)
        hits = int(top["truth"].sum())
        out[f"top_{int(round(fraction * 100))}_percent"] = {
            "k": k,
            "hits": hits,
            "hit_rate": _safe_div(hits, k),
            "positive_capture": _safe_div(hits, total_positive),
        }
    return out


def validation_metric_bundle(
    df: pd.DataFrame,
    score_column: str,
    label_column: str,
    threshold: float,
    top_k_fractions: tuple[float, ...],
    depth_column: str | None = None,
) -> dict:
    y_true = df[label_column].astype(int)
    y_score = df[score_column].astype(float).clip(0.0, 1.0)
    payload = {
        "n": int(len(df)),
        "num_reference_positive": int(y_true.sum()),
        "score_column": score_column,
        "label_column": label_column,
        "binary": binary_classification_metrics(y_true, y_score, threshold),
        "roc_auc": roc_auc_score(y_true, y_score),
        "top_k_overlap": top_k_overlap(y_true, y_score, top_k_fractions),
    }
    if depth_column and depth_column in df.columns:
        payload["spearman_score_vs_depth"] = spearman_correlation(y_score, df[depth_column])
    return payload


def _safe_div(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return float(numerator) / float(denominator)

