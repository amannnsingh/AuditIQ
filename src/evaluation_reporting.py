"""Export the frozen holdout metrics as local business reports and figures."""

import csv
import json
from pathlib import Path
from time import perf_counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from src.calibration_window import peak_memory_bytes

CATEGORY_ORDER = ("not_evaluated", "no_review_trigger", "low", "medium", "high", "critical")
COLORS = ["#8798a0", "#487892", "#408576", "#b48a30", "#b95933", "#832e45"]


def percentage(value):
    return "—" if value is None else f"{100 * value:.2f}%"


def store_figures(output, data):
    output.mkdir(parents=True, exist_ok=True)
    names = []
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    def save(fig, stem):
        path = output / f"{stem}.png"
        fig.savefig(path, dpi=145, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        names.append(path.name)

    def bars(family, keys, title, stem, field="n"):
        fig, ax = plt.subplots(figsize=(8.5, 4), layout="constrained")
        values = [data[family].get(key, {}).get(field) or 0 for key in keys]
        if field == "prevalence":
            values = [100 * value for value in values]
        containers = ax.bar([key.replace("_", " ") for key in keys], values, color="#237a85")
        ax.bar_label(containers, labels=[f"{value:.2f}%" if field == "prevalence" else f"{value:,}" for value in values],
                     padding=3, fontsize=9)
        ax.margins(y=.16)
        ax.tick_params(axis="x", labelrotation=20)
        ax.set(title=title, ylabel="Simulator-positive (%)" if field == "prevalence" else "Transactions")
        save(fig, stem)

    bars("risk_category", CATEGORY_ORDER, "Holdout risk categories", "risk_categories")
    bars("score", sorted(data["score"], key=int), "Observed holdout scores", "score_distribution")
    bars("risk_category", [key for key in CATEGORY_ORDER if key in data["risk_category"]],
         "Simulator fraud prevalence by risk category", "fraud_prevalence_by_risk", "prevalence")
    bars("rule_overlap", sorted(data["rule_overlap"], key=lambda key: -data["rule_overlap"][key]["n"]),
         "Overlap of review and diagnostic rule findings", "rule_overlap")

    for family, title, stem, order in (
        ("category_by_type", "Risk categories by transaction type", "risk_by_type", str),
        ("category_by_hour", "Risk categories by simulated hour", "risk_by_hour", int),
    ):
        if family not in data:
            continue
        segments = sorted({key.split("|", 1)[0] for key in data[family]}, key=order)
        fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
        bottom = np.zeros(len(segments))
        for category, color in zip(CATEGORY_ORDER, COLORS, strict=True):
            values = np.array([data[family].get(f"{key}|{category}", {}).get("n", 0) for key in segments])
            if values.any():
                ax.bar(segments, values, bottom=bottom, color=color, label=category.replace("_", " "))
                bottom += values
        ax.set(title=title, ylabel="Transactions")
        ax.legend(frameon=False)
        if family == "category_by_hour":
            ax.set(xlabel="Simulation hour")
            ax.tick_params(axis="x", labelrotation=90, labelsize=8)
        save(fig, stem)

    fig, axes = plt.subplots(2, 2, figsize=(8, 6.5), layout="constrained")
    for ax, (name, metric) in zip(axes.flat, sorted(data["strategy"].items()), strict=True):
        matrix = [[metric["tn"], metric["fp"]], [metric["fn"], metric["tp"]]]
        ax.imshow(np.log1p(matrix), cmap="Blues")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f"{matrix[i][j]:,}", ha="center", va="center",
                        color="white" if np.log1p(matrix[i][j]) > 5 else "#142f43")
        ax.set(xticks=[0, 1], yticks=[0, 1], xticklabels=["No review", "Review"],
               yticklabels=["Label 0", "Label 1"], title=name.replace("_", " "))
    save(fig, "confusion_matrices")

    points = [data["curve"][key] for key in sorted(data["curve"])]
    context = data["ranking"]["overall"]
    fig, ax = plt.subplots(figsize=(6.5, 4.5), layout="constrained")
    if context["positive"]:
        ax.step([row["recall"] for row in points], [row["precision"] for row in points],
                where="pre", color="#185883", marker="o")
        ax.axhline(data["population"]["holdout"]["prevalence"], color="#777777", ls="--",
                   label="Holdout prevalence")
        ax.legend(frameon=False)
    else:
        ax.text(.5, .5, "Undefined without simulator-positive labels", ha="center", transform=ax.transAxes)
    ax.set(title="Precision–recall across distinct score thresholds", xlabel="Recall", ylabel="Precision", xlim=(0, 1))
    save(fig, "precision_recall")

    fig, ax = plt.subplots(figsize=(6.5, 4.5), layout="constrained")
    if context["roc_auc"] is not None:
        ax.plot([row["fpr"] for row in points], [row["recall"] for row in points], marker="o", color="#185883")
        ax.plot([0, 1], [0, 1], color="#777777", ls="--")
    else:
        ax.text(.5, .5, "Undefined without both simulator label classes", ha="center", transform=ax.transAxes)
    ax.set(title="ROC across distinct score thresholds", xlabel="False positive rate", ylabel="True positive rate",
           xlim=(0, 1), ylim=(0, 1))
    save(fig, "roc_curve")

    capacities = sorted(data["capacity"].values(), key=lambda m: m["k"])
    fig, ax = plt.subplots(figsize=(7.5, 4.5), layout="constrained")
    if context["positive"]:
        x = [item["k"] for item in capacities]
        ax.plot(x, [100 * item["recall"] for item in capacities], color="#237a85", marker="o", label="Actual tie break")
        ax.fill_between(x, [100 * item["tie_min_recall"] for item in capacities],
                        [100 * item["tie_max_recall"] for item in capacities], color="#237a85", alpha=.20,
                        label="Best/worst boundary tie")
        ax.legend(frameon=False)
    ax.set(title="Review capacity versus simulator fraud coverage", xlabel="Transactions reviewed", ylabel="Recall (%)")
    save(fig, "capacity_recall")

    controls = data["control_applicable"]
    fig, ax = plt.subplots(figsize=(7.5, 4), layout="constrained")
    positions = np.arange(len(controls))
    ax.bar(positions - .17, [100 * (row["precision"] or 0) for row in controls.values()], .34,
           color="#237a85", label="Precision")
    ax.bar(positions + .17, [100 * (row["recall"] or 0) for row in controls.values()], .34,
           color="#b95933", label="Recall")
    for index, row in enumerate(controls.values()):
        for offset, metric in ((-.17, "precision"), (.17, "recall")):
            if row[metric] is None:
                ax.text(index + offset, 0, "N/A", ha="center", va="bottom", fontsize=8)
    ax.set(title="Individual control performance on applicable transactions", ylabel="Percent",
           xticks=positions, xticklabels=list(controls))
    ax.legend(frameon=False)
    save(fig, "control_comparison")
    return names


def write_report(run, metrics, reports):
    started = perf_counter()
    directory = reports / str(run["evaluation_run_id"])
    directory.mkdir(parents=True, exist_ok=True)
    tables = directory / "tables"
    tables.mkdir(exist_ok=True)
    grouped = {}
    for (family, key), row in metrics.items():
        grouped.setdefault(family, {})[key] = row
    for family, block in grouped.items():
        fields = sorted({field for row in block.values() for field in row})
        with (tables / f"{family}.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, ["key", *fields])
            writer.writeheader()
            writer.writerows(dict(row, key=key) for key, row in block.items())
    names = store_figures(directory / "figures", grouped)
    population = grouped["population"]["holdout"]
    overall = grouped["ranking"]["overall"]
    lines = [
        "# Audit IQ holdout evaluation", "",
        f"Simulation hours 49–96 contain {population['n']:,} scored transactions and "
        f"{population['positive']:,} simulator fraud positives ({percentage(population['prevalence'])}).",
        f"The common strategy population has {population['common_rows']:,} eligible transactions. "
        f"Uncovered transactions: {population['uncovered_rows']:,}. Amounts use unspecified currency.",
        "", "## Predefined review strategies", "",
        "| Strategy | Reviewed | TP | FP | TN | FN | Precision | Recall | F1 | Review rate | Positive value covered | Lift |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, row in grouped["strategy"].items():
        lift = f"{row['lift']:.2f}×" if row["lift"] is not None else "—"
        lines.append(f"| {name} | {row['reviewed']:,} | {row['tp']:,} | {row['fp']:,} | {row['tn']:,} | "
                     f"{row['fn']:,} | {percentage(row['precision'])} | {percentage(row['recall'])} | "
                     f"{percentage(row['f1'])} | {percentage(row['review_rate'])} | "
                     f"{percentage(row['fraud_value_coverage'])} | {lift} |")
    lines += ["", "Simulator label 0 does not resolve an audit finding. Review flags and diagnostics remain available "
              "for investigation. Balance diagnostics should be routed separately from weighted review triggers.",
              "", "## Ranking and queue capacity", "",
              f"Average Precision {overall['average_precision']}. ROC-AUC {overall['roc_auc']}.",
              "", "| Capacity | Reviewed | Captured positives | Precision | Recall | Possible captured positives within tie |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for key, row in sorted(grouped["capacity"].items(), key=lambda item: item[1]["k"]):
        lines.append(f"| {key} | {row['k']:,} | {row['tp']:,} | {percentage(row['precision'])} | "
                     f"{percentage(row['recall'])} | {row['tie_min_tp']}–{row['tie_max_tp']} |")
    lines += ["", "The tie range varies only the transactions selected within the boundary score. "
              "Source row ID fixes the actual selection. Small positive counts make segment rates and capacity comparisons sensitive to single rows.",
              "", f"Prediction SHA-256 {run['prediction_fingerprint']}.", ""]
    report = directory / "report.md"
    report.write_text("\n".join(lines), encoding="utf-8")
    result = {"evaluation": run, "metrics": grouped, "figures": names,
              "report_seconds": perf_counter() - started, "report_peak_client_bytes": peak_memory_bytes()}
    (directory / "summary.json").write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    return report
