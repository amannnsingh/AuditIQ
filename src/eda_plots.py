"""Static figures for the Phase 3 PaySim analysis."""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import seaborn as sns
from matplotlib.ticker import StrMethodFormatter

BLUE = "#17688c"
TEAL = "#297c72"
ORANGE = "#b65725"


def make_figures(output, frame, numeric, labeled_amounts, tables, config):
    output.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", palette=[BLUE, ORANGE, TEAL])
    files = []

    def save(fig, name):
        file = f"{name}.png"
        fig.savefig(output / file, dpi=145, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        files.append(file)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
    for ax, values, title, xlabel in (
        (axes[0], numeric["amount"], "Transaction amounts", "Amount (currency unspecified)"),
        (axes[1], np.log10(1 + numeric["amount"]), "Transaction amounts, log scale", "log10(1 + amount)"),
    ):
        ax.hist(values, bins=55, color=BLUE)
        ax.set(title=title, xlabel=xlabel, ylabel="Transactions")
    axes[0].set_xscale("linear")
    axes[0].xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
    save(fig, "amount_histograms")

    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for axis, field in zip(axes.flat, numeric.columns[1:], strict=True):
        values = numeric[field].dropna()
        axis.hist(np.sign(values) * np.log10(1 + values.abs()), bins=42, color=TEAL)
        axis.set(title=field.replace("_", " ").title(), xlabel="signed log10(1 + |balance|)", ylabel="Records")
    fig.suptitle("Customer balance distributions")
    save(fig, "balance_histograms")

    kinds = tables["transaction_types"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    axes[0].barh(kinds["transaction_type"], kinds["rows"], color=BLUE)
    axes[0].set(title="Transaction count by type", xlabel="Transactions")
    axes[1].barh(kinds["transaction_type"], kinds["total_amount"].astype(float) / 1e9, color=TEAL)
    axes[1].set(title="Transaction value by type", xlabel="Amount (billions)")
    save(fig, "transaction_types")

    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    amounts = frame[["transaction_type"]].assign(log_amount=np.log10(1 + numeric["amount"]))
    sns.boxplot(data=amounts, x="log_amount", y="transaction_type", showfliers=False, color=BLUE, ax=ax)
    ax.set(title="Transaction amount by type", xlabel="log10(1 + amount)", ylabel="",)
    fig.text(.99, .01, "Boxes use full groups. Outlier markers omitted.", ha="right", fontsize=8)
    save(fig, "amount_by_type_boxplot")

    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    balance_long = numeric.iloc[:, 1:].rename(columns=lambda field: field.replace("_", " ")).melt(
        var_name="balance", value_name="value"
    ).dropna()
    balance_long["signed_log"] = np.sign(balance_long["value"]) * np.log10(1 + balance_long["value"].abs())
    sns.boxplot(data=balance_long, x="signed_log", y="balance", showfliers=False, color=TEAL, ax=ax)
    ax.set(title="Customer balances by balance field", xlabel="signed log10(1 + |balance|)", ylabel="")
    save(fig, "balance_boxplot")

    fig, axes = plt.subplots(2, 2, figsize=(10, 7), layout="constrained")
    for axis, field in zip(axes.flat, numeric.columns[1:], strict=True):
        sample = numeric[["amount", field]].dropna()
        sample = sample.sample(n=min(config["scatter_sample_size"], len(sample)), random_state=config["scatter_seed"])
        x = np.sign(sample[field]) * np.log10(1 + sample[field].abs())
        axis.scatter(x, np.log10(1 + sample["amount"]), s=6, alpha=.23, linewidths=0, color=BLUE)
        axis.set(title=field.replace("_", " ").title(),
                 xlabel="signed log10(1 + |balance|)", ylabel="log10(1 + amount)")
    fig.suptitle("Amount versus customer balance fields")
    save(fig, "amount_balance_scatter")

    for method in ("pearson", "spearman"):
        fig, ax = plt.subplots(figsize=(8.2, 5.2), layout="constrained")
        correlations = tables[method].set_index("field")
        correlations = correlations.rename(index=lambda s: s.replace("_", " "), columns=lambda s: s.replace("_", " "))
        sns.heatmap(correlations, annot=True, fmt=".2f", center=0, vmin=-1, vmax=1, cmap="vlag", ax=ax)
        ax.set(title=f"{method.title()} correlation (pairwise available values)", ylabel="")
        save(fig, f"{method}_correlations")

    hours = tables["hourly"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for axis, column, title, divisor in (
        (axes[0, 0], "rows", "Hourly transactions", 1),
        (axes[0, 1], "total_amount", "Hourly value (billions)", 1e9),
        (axes[1, 0], "median", "Typical amount by hour (thousands)", 1e3),
        (axes[1, 1], "cumulative_amount", "Cumulative value (billions)", 1e9),
    ):
        axis.plot(hours["simulation_hour"], hours[column].astype(float) / divisor, marker="o", color=BLUE)
        axis.set(title=title, xlabel="Simulation hour", xticks=hours["simulation_hour"])
    axes[1, 0].plot(hours["simulation_hour"], hours["average_amount"].astype(float) / 1e3,
                    marker=".", color=ORANGE, label="Mean")
    axes[1, 0].lines[0].set_label("Median")
    axes[1, 0].legend()
    save(fig, "hourly_activity")

    fig, ax = plt.subplots(figsize=(8, 5), layout="constrained")
    hour_by_type = tables["hour_by_type"].pivot(index="transaction_type", columns="simulation_hour", values="rows")
    sns.heatmap(hour_by_type.fillna(0).astype(int), annot=True, fmt=",d", cmap="Blues", ax=ax)
    ax.set(title="Transaction count by type and simulation hour", xlabel="Simulation hour", ylabel="")
    save(fig, "hour_by_type_heatmap")

    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    for side, group in tables["accounts"].groupby("side"):
        ax.plot(group["value_rank"] / len(group) * 100, group["cumulative_share_pct"].astype(float),
                label=side.title())
    ax.plot([0, 100], [0, 100], color="grey", linestyle="--", label="Equal value share")
    ax.set(title="Cumulative value by highest-volume accounts", xlabel="Share of accounts (%)", ylabel="Share of amount (%)")
    ax.legend()
    save(fig, "account_concentration")

    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    threshold_rates = tables["thresholds"].pivot(index="transaction_type", columns="method", values="exceeds_pct")
    sns.heatmap(threshold_rates.astype(float), annot=True, fmt=".2f", cmap="YlOrBr", ax=ax)
    ax.set(title="Candidate thresholds and review workload (%)", xlabel="Candidate method", ylabel="")
    save(fig, "threshold_workload")

    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    log_amount = np.log10(1 + labeled_amounts["amount"].astype(float))
    shared_bins = np.linspace(log_amount.min(), log_amount.max(), 31)
    for flag, color, label in ((False, BLUE, "Simulator label 0"), (True, ORANGE, "Simulator label 1")):
        values = log_amount[labeled_amounts["is_fraud"].eq(flag)]
        ax.hist(values, bins=shared_bins, weights=np.full(len(values), 100 / len(values)),
                histtype="step", linewidth=2, color=color, label=f"{label} (n={len(values):,})")
    ax.set(title="Retrospective amount distributions by simulator label",
           xlabel="log10(1 + amount)", ylabel="Within-label transactions per bin (%)")
    ax.legend()
    save(fig, "fraud_amount_distributions")

    fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
    labels = tables["fraud_by_hour"]
    ax.bar(labels["simulation_hour"], labels["fraud_pct"], color=ORANGE)
    ax.set(title="Simulator fraud prevalence by hour", xlabel="Simulation hour",
           ylabel="Fraud-positive rows (%)", xticks=labels["simulation_hour"])
    save(fig, "fraud_prevalence_by_hour")
    return files
