"""Public Audit IQ demo served from a small immutable aggregate snapshot."""
import json
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).resolve().parent / "data" / "aggregates.json"
POWER_BI_SCREENSHOTS = Path(__file__).resolve().parents[1] / "showcase" / "powerbi" / "screenshots"
TEAL, BLUE, AMBER, NAVY = "#0F766E", "#356A9A", "#B57820", "#14283C"
STRATEGIES = {
    "A_all_findings": "A · All findings",
    "B_review_only": "B · Weighted reviews",
    "C_score_ge_25": "C · Score ≥25",
    "D_score_ge_40": "D · Score ≥40",
}


@st.cache_data(show_spinner=False)
def load_data():
    return json.loads(DATA.read_text(encoding="utf-8"))


def chart(trace, x_label="", y_label="", percent=False):
    fig = go.Figure(trace)
    fig.update_layout(
        template="plotly_white", height=315, margin=dict(l=12, r=16, t=14, b=12),
        font=dict(color=NAVY), xaxis_title=x_label, yaxis_title=y_label,
        hoverlabel=dict(bgcolor="white"), showlegend=False, paper_bgcolor="#FFFFFF",
    )
    fig.update_yaxes(gridcolor="#E7EDF2", rangemode="tozero")
    if percent:
        fig.update_yaxes(tickformat=".0%", range=[0, 1.05])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def overview(cohort):
    totals = cohort["totals"]
    disposition = cohort["transaction_disposition"]
    cols = st.columns(4)
    values = (
        ("Transactions", f"{totals['transactions']:,}"),
        ("Recorded value", f"{float(totals['recorded_value']):,.2f}"),
        ("Weighted review triggers", f"{disposition['weighted_review']:,}"),
        ("Diagnostic only", f"{disposition['diagnostic_only']:,}"),
    )
    for col, (label, value) in zip(cols, values):
        col.metric(label, value, border=True)
    st.caption("Amount units are unspecified. Hours refer to the simulation clock.")
    left, right = st.columns([3, 2])
    with left:
        st.subheader("Transactions by simulation hour")
        series = cohort["hours"]
        chart(go.Scatter(
            x=[row["simulation_hour"] for row in series], y=[row["transactions"] for row in series],
            mode="lines+markers", line=dict(color=TEAL, width=3), marker=dict(size=5),
            fill="tozeroy", fillcolor="rgba(15,118,110,0.12)",
            hovertemplate="Hour %{x} · %{y:,} transactions<extra></extra>",
        ), "Simulation hour", "Transactions")
    with right:
        st.subheader("Transaction mix")
        series = sorted(cohort["types"], key=lambda row: row["transactions"])
        chart(go.Bar(
            x=[row["transactions"] for row in series], y=[row["transaction_type"] for row in series],
            orientation="h", marker_color=BLUE,
            hovertemplate="%{y} · %{x:,} transactions<extra></extra>",
        ), "Transactions")
    st.dataframe([
        {"Transaction type": row["transaction_type"], "Transactions": row["transactions"],
         "Recorded value": float(row["recorded_value"])}
        for row in cohort["types"]
    ], hide_index=True, width="stretch",
       column_config={"Recorded value": st.column_config.NumberColumn(format="localized")})


def controls(cohort):
    st.subheader("Finding records by classification")
    series = cohort["findings"]
    chart(go.Bar(
        x=[row["classification"].replace("_", " ").title() for row in series],
        y=[row["findings"] for row in series], marker_color=TEAL,
        hovertemplate="%{x} · %{y:,} findings<extra></extra>",
    ), "", "Finding records")
    st.caption("One transaction can produce several finding records. Diagnostic findings help assess data and control quality.")
    st.subheader("Audit control execution")
    st.dataframe([
        {"Control": row["rule_id"], "Rule": row["rule_name"], "Status": row["execution_status"],
         "Eligible": row["eligible"], "Evaluated": row["evaluated"],
         "Flagged": row["flagged"], "Finding records": row["exception_count"]}
        for row in cohort["controls"]
    ], hide_index=True, width="stretch")


def risk_monitoring(cohort):
    priority = sum(row["transactions"] for row in cohort["categories"]
                   if row["risk_category"] in {"High", "Critical"})
    metrics = st.columns(3)
    metrics[0].metric("Weighted review triggers", f"{cohort['transaction_disposition']['weighted_review']:,}", border=True)
    metrics[1].metric("High-priority transactions", f"{priority:,}", border=True)
    metrics[2].metric("Diagnostic only", f"{cohort['transaction_disposition']['diagnostic_only']:,}", border=True)
    left, right = st.columns(2)
    with left:
        st.subheader("Risk categories")
        series = cohort["categories"]
        colors = {"No review trigger": "#8293A2", "Not evaluated": "#8293A2",
                  "Low": BLUE, "Medium": AMBER, "High": "#B84E29", "Critical": "#852A38"}
        chart(go.Bar(
            x=[row["risk_category"] for row in series], y=[row["transactions"] for row in series],
            marker_color=[colors[row["risk_category"]] for row in series],
            hovertemplate="%{x} · %{y:,} transactions<extra></extra>",
        ), "", "Transactions")
    with right:
        st.subheader("Transaction review disposition")
        series = cohort["transaction_disposition"]
        chart(go.Bar(
            x=["Weighted review", "Diagnostic only", "Neither"],
            y=[series["weighted_review"], series["diagnostic_only"], series["neither"]],
            marker_color=[TEAL, AMBER, "#8293A2"],
            hovertemplate="%{x} · %{y:,} transactions<extra></extra>",
        ), "", "Transactions")
    st.caption("Categories prioritize review. Diagnostic-only transactions have diagnostic findings and no weighted review trigger.")


def investigation():
    st.info("Illustrative walkthrough · fictional scenarios created for this demo. Your selections are not saved.")
    cases = {
        "Unusually large transfer": (
            "R02 · High-value transactions", "A transfer is above its configured amount threshold.",
            "Check the threshold for the transaction type and units, then request the authorization and purpose of the transfer.",
            "Record the supporting documentation and escalate only if the exception remains unexplained.",
        ),
        "Possible duplicate payment": (
            "R01 · Potential duplicate transactions", "Two payments share the configured matching fields and simulation hour.",
            "Compare payment references and supporting records to distinguish a retry from separate legitimate payments.",
            "Record which records were compared and escalate if a duplicate is substantiated.",
        ),
        "Balance discrepancy": (
            "R03 · Balance reconciliation diagnostics", "A recorded balance change differs from its expected movement.",
            "Review leg applicability and the reconciliation residual before interpreting the discrepancy.",
            "Route an unresolved discrepancy to data-quality review. A diagnostic finding alone adds no review points.",
        ),
    }
    scenario = st.selectbox("Illustrative scenario", list(cases))
    control, signal, evidence, disposition = cases[scenario]
    step = st.radio("Investigation step", ("Triage", "Review evidence", "Decide next action"), horizontal=True)
    with st.container(border=True):
        st.subheader(control)
        st.write({"Triage": signal, "Review evidence": evidence, "Decide next action": disposition}[step])


def evaluation(snapshot):
    st.subheader("Frozen Holdout · strategy comparison")
    st.caption("Evaluation always uses the same 29,310 Holdout transactions and original simulated outcomes.")
    strategies = {row["metric_key"]: row for row in snapshot["strategies"]}
    selected = st.selectbox("Review strategy", list(strategies), index=3, format_func=STRATEGIES.__getitem__)
    row = strategies[selected]
    cols = st.columns(5)
    for col, label, value in zip(cols, ("Precision", "Recall", "F1", "Lift", "Reviewed"), (
        f"{row['precision']:.2%}", f"{row['recall']:.2%}", f"{row['f1']:.2%}",
        f"{row['lift']:.2f}×", f"{row['tp'] + row['fp']:,}",
    )):
        col.metric(label, value, border=True)
    st.info(f"This strategy reduces workload by {1-row['review_rate']:.2%} versus reviewing every Holdout transaction. "
            f"It captures {row['tp']:,} simulator positives and leaves {row['fn']:,} outside the review queue.")
    matrix, ranking = st.columns(2)
    with matrix:
        st.subheader("Confusion matrix")
        st.table([
            {"Simulator outcome": "Positive", "Queued": row["tp"], "Outside queue": row["fn"]},
            {"Simulator outcome": "Negative", "Queued": row["fp"], "Outside queue": row["tn"]},
        ])
    with ranking:
        st.subheader("Score ranking")
        st.metric("Average precision", f"{snapshot['ranking']['average_precision']:.3f}")
        st.metric("ROC AUC", f"{snapshot['ranking']['roc_auc']:.3f}")
        st.caption("These summaries evaluate ranking across thresholds.")
    st.dataframe([
        {"Strategy": STRATEGIES[key], "Reviewed": item["tp"] + item["fp"],
         "Precision": f"{item['precision']:.2%}", "Recall": f"{item['recall']:.2%}", "Lift": f"{item['lift']:.2f}×"}
        for key, item in strategies.items()
    ], hide_index=True, width="stretch")


def methodology(data):
    st.subheader("From transactions to a review queue")
    st.markdown("""
1. **Validate and scope.** The local pipeline validates source records and separates development, calibration and holdout by simulation hour.
2. **Run the controls.** Versioned rules evaluate transaction patterns. Weighted triggers and diagnostic findings have different interpretations.
3. **Prioritize review.** Control contributions, amount adjustments and caps produce an explainable score.
4. **Evaluate on holdout.** Predictions are frozen before simulated outcomes are released. The fixed holdout supports comparison of review workload and recall.
""")
    st.caption("This portfolio demo uses simulated data. Scores prioritize internal review. It provides no production fraud detection or compliance certification.")
    p = data["provenance"]
    with st.expander("Snapshot provenance"):
        st.write(f"{p['dataset']} · exported {p['exported_at_utc']} · data terms {p['data_license']}")
        st.write(f"Frozen evaluation ID · {p['evaluation_id']}")
        for name, cohort in data["cohorts"].items():
            st.write(f"{name} dataset ID · {cohort['ids']['dataset_id']}")
    st.markdown("[PaySim dataset](https://www.kaggle.com/datasets/ealaxi/paysim1) · "
                "[Data license](https://creativecommons.org/licenses/by-sa/4.0/) · "
                "[Audit IQ source and methodology](https://github.com/amannnsingh/AuditIQ)")
    power_bi_showcase()


def power_bi_showcase():
    st.divider()
    st.subheader("Power BI showcase")
    st.caption("Static captures from the verified Power BI Desktop report. Detailed rows are withheld.")
    st.markdown(
        "PostgreSQL reporting views feed typed Power Query imports. Separate transaction, finding and score facts "
        "preserve their own grain. DAX binds operational counts to the selected run and keeps frozen evaluation "
        "separate from financial filters."
    )
    pages = (
        ("Executive Financial Overview", "executive.jpg",
         "Compare recorded value and volume by cohort, transaction type and simulation hour."),
        ("Risk and Internal Control Monitoring", "risk-controls.jpg",
         "Separate diagnostic findings from review triggers, check control coverage and compare frozen strategies."),
        ("Transaction Investigation", "investigation.jpg",
         "Drill into selected transactions, inspect balances and risk contributions, then return via the source tab."),
    )
    for title, filename, detail in pages:
        with st.expander(title, expanded=filename == "executive.jpg"):
            st.write(detail)
            st.image(str(POWER_BI_SCREENSHOTS / filename), caption=title)
    st.markdown(
        "[Power BI walkthrough, DAX and evidence](https://github.com/amannnsingh/AuditIQ/tree/main/showcase/powerbi) · "
        "[Editable PBIP project](https://github.com/amannnsingh/AuditIQ/tree/main/dashboards/powerbi/report) · "
        "[Local setup and refresh](https://github.com/amannnsingh/AuditIQ/blob/main/docs/powerbi_setup.md)"
    )
    st.caption("Clone the repository and open AuditIQ.pbip in Power BI Desktop with its adjacent folders. "
               "Local refresh uses the read-only PostgreSQL reporting role.")


def choose_cohort(label):
    cohorts = load_data()["cohorts"]
    return cohorts[st.radio(label, tuple(cohorts), index=1, horizontal=True)]


def main():
    st.set_page_config(page_title="Audit IQ · Financial Risk & Audit Analytics", page_icon="📊", layout="wide")
    pages = [
        st.Page(lambda: overview(choose_cohort("Financial cohort")), title="Executive Overview", default=True),
        st.Page(lambda: controls(choose_cohort("Audit cohort")), title="Audit Controls", url_path="audit-controls"),
        st.Page(lambda: risk_monitoring(choose_cohort("Risk cohort")), title="Risk Monitoring", url_path="risk-monitoring"),
        st.Page(investigation, title="Investigation Demo", url_path="investigation"),
        st.Page(lambda: evaluation(load_data()["evaluation"]), title="Performance and Evaluation", url_path="evaluation"),
        st.Page(lambda: methodology(load_data()), title="About the Project", url_path="about"),
    ]
    page = st.navigation(pages, position="top")
    st.title(page.title)
    st.caption("Audit IQ · Financial risk and internal audit analytics · Read-only PaySim demo")
    page.run()


if __name__ == "__main__":
    main()
