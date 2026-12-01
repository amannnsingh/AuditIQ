"""Predefined metrics against simulator fraud labels. No model fitting."""

from collections import defaultdict
from decimal import Decimal
from itertools import groupby
from math import ceil

PROTOCOL = {
    "version": "paysim-temporal-holdout-v1",
    "strategies": {
        "A": "any review or diagnostic finding",
        "B": "any review finding",
        "C": "risk score >= 25",
        "D": "risk score >= 40",
        "E": "one strategy per active applicable control; also report conditioned metrics",
    },
    "common_population": "at least one active control evaluated the row; uncovered rows are reported separately",
    "review_capacities": [100, 500, 1000, "1%", "5%"],
    "ranking": "descending final score, then ascending source row ID in C collation",
    "ties": "AP and AUC treat equal scores as a block; top-K includes worst/best boundary tie sensitivity",
    "zero_denominators": "undefined ratios are null",
}


def ratio(numerator, denominator):
    return float(numerator / denominator) if denominator else None


def confusion(rows, trigger):
    tp = fp = tn = fn = 0
    positive_value = captured_value = reviewed_value = total_value = Decimal(0)
    for row in rows:
        predicted = trigger(row)
        actual = row["is_fraud"]
        amount = Decimal(str(row["amount"]))
        total_value += amount
        if actual:
            positive_value += amount
        if predicted:
            reviewed_value += amount
        if predicted and actual:
            tp += 1
            captured_value += amount
        elif predicted:
            fp += 1
        elif actual:
            fn += 1
        else:
            tn += 1
    n = tp + fp + tn + fn
    positives = tp + fn
    reviewed = tp + fp
    return {
        "n": n, "positive": positives, "reviewed": reviewed, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "precision": ratio(tp, reviewed), "recall": ratio(tp, positives),
        "f1": ratio(2 * tp, 2 * tp + fp + fn), "accuracy": ratio(tp + tn, n),
        "specificity": ratio(tn, tn + fp), "false_positive_rate": ratio(fp, tn + fp),
        "review_rate": ratio(reviewed, n), "prevalence": ratio(positives, n),
        "fraud_value_coverage": ratio(captured_value, positive_value),
        "lift": ratio(tp * n, reviewed * positives),
        "total_amount": str(total_value), "reviewed_amount": str(reviewed_value),
        "simulator_positive_amount": str(positive_value), "captured_simulator_positive_amount": str(captured_value),
    }


def triggered(row):
    return set(row["triggered_review_rules"]) | set(row["diagnostic_rules"])


def capacity_targets(n):
    return (("top_100", 100), ("top_500", 500), ("top_1000", 1000),
            ("top_1pct", ceil(n / 100)), ("top_5pct", ceil(n / 20)))


def ranking(rows):
    ordered = sorted(rows, key=lambda row: (-row["final_score"], row["source_row_id"]))
    n = len(ordered)
    positives = sum(row["is_fraud"] for row in ordered)
    negatives = n - positives
    points = [{"threshold": None, "reviewed": 0, "precision": 1.0,
               "recall": 0.0 if positives else None, "fpr": 0.0 if negatives else None}]
    ranges = {}
    retrieved = hits = 0
    for score, tied in groupby(ordered, key=lambda row: row["final_score"]):
        group = list(tied)
        group_hits = sum(row["is_fraud"] for row in group)
        ranges[score] = (retrieved, hits, len(group), group_hits)
        retrieved += len(group)
        hits += group_hits
        points.append({"threshold": score, "reviewed": retrieved, "precision": ratio(hits, retrieved),
                       "recall": ratio(hits, positives), "fpr": ratio(retrieved - hits, negatives)})
    ap = sum((b["recall"] - a["recall"]) * b["precision"] for a, b in zip(points, points[1:])) if positives else None
    auc = (sum((b["fpr"] - a["fpr"]) * (a["recall"] + b["recall"]) / 2
               for a, b in zip(points, points[1:])) if positives and negatives else None)
    capacities = {}
    total_positive_amount = sum((Decimal(str(row["amount"])) for row in ordered if row["is_fraud"]), Decimal(0))
    for name, requested in capacity_targets(n):
        k = min(n, requested)
        boundary = ordered[k - 1]["final_score"] if k else None
        prior, tp_prior, block, block_positives = ranges.get(boundary, (0, 0, 0, 0))
        slots = k - prior
        actual = sum(row["is_fraud"] for row in ordered[:k])
        min_tp = tp_prior + max(0, slots - (block - block_positives))
        max_tp = tp_prior + min(slots, block_positives)
        captured = sum((Decimal(str(row["amount"])) for row in ordered[:k] if row["is_fraud"]), Decimal(0))
        capacities[name] = {
            "requested": requested, "k": k, "tp": actual, "precision": ratio(actual, k),
            "recall": ratio(actual, positives), "lift": ratio(actual * n, k * positives),
            "review_rate": ratio(k, n), "fraud_value_coverage": ratio(captured, total_positive_amount),
            "boundary_score": boundary, "boundary_block": block, "slots_in_boundary": slots,
            "tie_min_tp": min_tp, "tie_max_tp": max_tp,
            "tie_min_recall": ratio(min_tp, positives), "tie_max_recall": ratio(max_tp, positives),
        }
    return {"average_precision": ap, "roc_auc": auc, "positive": positives, "negative": negatives,
            "points": points, "capacities": capacities}


def calculate(rows, active_rules):
    eligible = [row for row in rows if set(row["evaluated_rules"]) & active_rules]
    metrics = {
        ("population", "holdout"): dict(confusion(rows, lambda row: False), common_rows=len(eligible),
                                       uncovered_rows=len(rows) - len(eligible)),
        ("strategy", "A_all_findings"): confusion(eligible, lambda row: bool(triggered(row))),
        ("strategy", "B_review_only"): confusion(eligible, lambda row: bool(row["triggered_review_rules"])),
        ("strategy", "C_score_ge_25"): confusion(eligible, lambda row: row["final_score"] >= 25),
        ("strategy", "D_score_ge_40"): confusion(eligible, lambda row: row["final_score"] >= 40),
    }
    for rule in sorted(active_rules):
        conditioned = [row for row in eligible if rule in row["evaluated_rules"]]
        metrics["control_common", rule] = confusion(eligible, lambda row: rule in triggered(row))
        metrics["control_applicable", rule] = confusion(conditioned, lambda row: rule in triggered(row))
    rank = ranking(eligible)
    metrics["ranking", "overall"] = {key: rank[key] for key in ("average_precision", "roc_auc", "positive", "negative")}
    for index, point in enumerate(rank["points"]):
        metrics["curve", f"{index:04}"] = point
    for key, values in rank["capacities"].items():
        metrics["capacity", key] = values

    segments = defaultdict(list)
    for row in rows:
        rules = triggered(row)
        for family, value in (
            ("transaction_type", row["transaction_type"]), ("hour", row["simulation_hour"]),
            ("risk_category", row["category"]), ("trigger_count", len(rules)), ("score", row["final_score"]),
            ("rule_overlap", "+".join(sorted(rules)) or "none"),
            ("category_by_type", f"{row['transaction_type']}|{row['category']}"),
            ("category_by_hour", f"{row['simulation_hour']}|{row['category']}"),
        ):
            segments[family, str(value)].append(row)
        for rule in rules:
            segments["triggered_rule", rule].append(row)
    for (family, key), group in segments.items():
        values = confusion(group, lambda row: bool(row["triggered_review_rules"]))
        metrics[family, key] = {name: values[name] for name in (
            "n", "positive", "prevalence", "reviewed", "review_rate", "total_amount", "simulator_positive_amount",
        )}
    return metrics
