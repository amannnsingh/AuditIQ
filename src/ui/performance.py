"""Read-only evaluation of the frozen PaySim holdout."""

import plotly.graph_objects as go
import streamlit as st

from src.ui.components import TEAL, NAVY, cards, chart, display_table, format_id, header, percentage, plot
from src.workspace import evaluation_metrics, frozen_evaluations

STRATEGIES = {
    "A_all_findings": "A · All findings",
    "B_review_only": "B · Weighted review triggers",
    "C_score_ge_25": "C · Score ≥25",
    "D_score_ge_40": "D · Score ≥40",
}


def render(_engine, connection, _scope, _dataset, _datasets):
    header("Performance and Evaluation", "Read-only comparison against the original simulator labels.")
    runs = {row["evaluation_run_id"]: row for row in frozen_evaluations(connection)}
    if not runs:
        st.info("No frozen evaluations are available.")
        return
    selected = st.selectbox("Frozen evaluation", list(runs), format_func=lambda key: str(key))
    run = runs[selected]
    data = evaluation_metrics(connection, selected)
    population = data["population"]["holdout"]
    p = run["protocol"]
    cards([("Development hours", f"{run['development_start']}–{run['development_end']}"),
           ("Calibration hours", f"{run['calibration_start']}–{run['calibration_end']}"),
           ("Holdout hours", f"{p['first_hour']}–{p['last_hour']}"),
           ("Simulator-positive prevalence", percentage(population["prevalence"]))])
    st.caption(f"Calibration profile {run['calibration_profile_id']} · Scoring profile {run['scoring_profile_id']} "
               f"({run['configuration_version']}) · Holdout dataset {format_id(run['dataset_id'])}")
    with st.expander("Prediction and protocol identifiers"):
        st.text(f"Prediction SHA-256 {run['prediction_fingerprint']}")
        st.text(f"Audit run {run['audit_run_id']} · Scoring run {run['scoring_run_id']}")
        st.json(p, expanded=False)
    choice = st.radio("Evaluation strategy", list(STRATEGIES), index=3, horizontal=True,
                      format_func=STRATEGIES.get)
    selected_metrics = data["strategy"][choice]
    cards([("Precision", percentage(selected_metrics["precision"])),
           ("Recall", percentage(selected_metrics["recall"])), ("F1 score", percentage(selected_metrics["f1"])),
           ("Lift", f"{selected_metrics['lift']:.2f}×" if selected_metrics["lift"] is not None else "—"),
           ("Review rate", percentage(selected_metrics["review_rate"])),
           ("False positive rate", percentage(selected_metrics["false_positive_rate"])),
           ("Simulator-positive value covered", percentage(selected_metrics["fraud_value_coverage"]))])
    st.caption(f"All strategies use the same {population['common_rows']:,} eligible transactions. Amounts use unspecified currency.")
    with st.container(border=True):
        st.subheader("Confusion matrix")
        display_table([
            {"Simulator label": "Positive", "Flagged": selected_metrics["tp"], "Unflagged": selected_metrics["fn"]},
            {"Simulator label": "Negative", "Flagged": selected_metrics["fp"], "Unflagged": selected_metrics["tn"]},
        ])
    left, right = st.columns(2)
    points = list(data.get("curve", {}).values())
    ranking = data["ranking"]["overall"]
    with left:
        figure = go.Figure(go.Scatter(x=[point["recall"] for point in points], y=[point["precision"] for point in points],
                                      mode="lines+markers", line={"color": TEAL, "shape": "vh"}))
        figure.update_xaxes(title="Recall")
        figure.update_yaxes(title="Precision")
        plot(figure, f"Precision–recall · AP {ranking['average_precision']:.4f}"
             if ranking["average_precision"] is not None else "Precision–recall · undefined")
    with right:
        figure = go.Figure(go.Scatter(x=[point["fpr"] for point in points], y=[point["recall"] for point in points],
                                      mode="lines+markers", line={"color": NAVY}))
        figure.add_scatter(x=[0, 1], y=[0, 1], line={"dash": "dot", "color": "#7D8FA3"}, showlegend=False)
        figure.update_xaxes(title="False positive rate")
        figure.update_yaxes(title="True positive rate")
        plot(figure, f"ROC · AUC {ranking['roc_auc']:.4f}" if ranking["roc_auc"] is not None else "ROC · undefined")
    st.subheader("Control comparison")
    control = [{"control": name, "eligible": item["n"], "reviewed": item["reviewed"], "positives_captured": item["tp"],
                "precision": percentage(item["precision"]), "recall": percentage(item["recall"])}
               for name, item in data["control_applicable"].items()]
    display_table(control)
    comparisons = [{"strategy": STRATEGIES[key], "review_percent": 100 * row["review_rate"],
                    "positive_recall_percent": 100 * row["recall"], "reviewed": row["reviewed"]}
                   for key, row in data["strategy"].items() if row["review_rate"] is not None and row["recall"] is not None]
    chart(comparisons, kind="bar", x="strategy", y="positive_recall_percent", title="Simulator positives captured by strategy (%)")
    with st.expander("Review workload and fraud coverage"):
        display_table(comparisons)
    st.subheader("Risk category evaluation")
    display_table([{"category": category, "population": item["n"], "simulator_positives": item["positive"],
                    "prevalence": percentage(item["prevalence"])} for category, item in data["risk_category"].items()])
    st.subheader("Ranking capacity")
    capacities = sorted(data["capacity"].items(), key=lambda item: item[1]["k"])
    display_table([{"capacity": key, "reviewed": item["k"], "positives": item["tp"],
                    "precision": percentage(item["precision"]), "recall": percentage(item["recall"]),
                    "tied range": f"{item['tie_min_tp']}–{item['tie_max_tp']}"} for key, item in capacities])
    st.caption("Equal scores use the frozen source-row ordering. The tied range shows sensitivity to another selection within the boundary score. Scores express review points. Simulator labels do not settle real audit findings.")
