"""Executive dashboard and risk control monitoring."""

import streamlit as st

from src.ui.components import (
    amount, cards, chart, chart_for, compact_amount, demo_metrics, display_table, filter_panel, header, hero,
    percentage, quantity, scope_line,
)
from src.workspace import breakdown, control_results, metrics


def overview(_engine, connection, scope, dataset, _datasets):
    if scope is None:
        header("Executive overview")
        st.info("Load a dataset on Data Management to begin.")
        return
    hero(dataset)
    scope_line(scope, dataset)
    filters = filter_panel(connection, scope, dataset, "overview")
    demo = dataset["purpose"] in {"Development", "Holdout"}
    values = (demo_metrics(scope, filters, st.session_state.get("data_revision", 0)) if demo
              else metrics(connection, scope, filters))
    currency = "Currency unspecified" if values["currency"] in ("Unspecified", None) else values["currency"]
    mixed = values["currency_count"] > 1
    review = values["review_triggers"] / values["scored"] if values["scored"] else None
    cards([
        ("Transactions", quantity(values["transactions"])),
        ("Transaction value", "Mixed currencies" if mixed else compact_amount(values["total_amount"])),
        ("Average amount", "Mixed currencies" if mixed else compact_amount(values["average_amount"])),
        ("Unique flagged", quantity(values["unique_flagged"]) if scope.audit_id else "—"),
        ("Weighted review triggers", quantity(values["review_triggers"]) if scope.scoring_id else "—"),
        ("High priority", quantity(values["high_priority"]) if scope.scoring_id else "—"),
        ("Diagnostic only", quantity(values["diagnostic_only"]) if scope.audit_id else "—"),
        ("Audit exceptions", quantity(values["exceptions"]) if scope.audit_id else "—"),
        ("Review rate", percentage(review)),
    ], columns=5)
    st.caption(
        f"{currency if not mixed else 'Values are grouped by currency'}. Review rate uses "
        f"{quantity(values['scored'])} scored rows in this selection."
    )
    if not mixed and values["transactions"]:
        st.caption(f"Exact amounts · Total {amount(values['total_amount'])} · Average {amount(values['average_amount'])}")
    if not values["transactions"]:
        st.info("No transactions match these filters.")
        return
    left, right = st.columns(2)
    hourly = breakdown(connection, scope, filters, "hour")
    with left:
        chart(hourly, kind="line", x="simulation_hour", y="transactions", color="currency", title="Transactions by simulation hour")
    with right:
        chart(hourly, kind="line", x="simulation_hour", y="value", color="currency", title="Transaction value by simulation hour")
    left, right = st.columns(2)
    kinds = breakdown(connection, scope, filters, "type")
    with left:
        chart(kinds, kind="bar", x="transaction_type", y="transactions", color="currency", title="Transaction types by count")
    with right:
        chart(kinds, kind="bar", x="transaction_type", y="value", color="currency", title="Transaction value by type")
    left, right = st.columns(2)
    with left:
        chart_for(connection, scope, filters, "category", kind="bar", x="category", y="transactions",
                  color="category", title="Risk category distribution")
    with right:
        chart_for(connection, scope, filters, "controls", kind="bar", x="rule_id", y="findings",
                  color="classification", title="Findings by control")
    st.subheader("Top accounts")
    if mixed:
        st.info("Select a currency to rank accounts by value.")
    else:
        side = st.radio("Account side", ["Senders", "Receivers"], horizontal=True)
        chart_for(connection, scope, filters, side.lower(), kind="bar", x="value", y="account",
                  horizontal=True, title=f"Top {side.lower()} by recorded value")
    with st.expander("How to use the demo"):
        st.markdown(
            "Use the sidebar to move between the original Development and the evaluated Holdout. "
            "Five controls check duplicates, high values, reconciliation, unusual amounts, and repeated payments. "
            "Open **Investigation Workspace** to inspect a transaction and save a case. "
            "Open **Performance and Evaluation** to see how frozen holdout predictions compare with simulator labels."
        )


def monitoring(_engine, connection, scope, dataset, _datasets):
    header("Risk and Control Monitoring", "Compare review workload with reconciliation diagnostics.")
    scope_line(scope, dataset)
    if not scope:
        return
    filters = filter_panel(connection, scope, dataset, "monitoring")
    values = metrics(connection, scope, filters)
    cards([("Evaluated in scoring coverage", quantity(values["evaluated"]) if scope.scoring_id else "—"),
           ("Unique flagged", quantity(values["unique_flagged"])),
           ("Exception records", quantity(values["exceptions"])),
           ("Weighted review triggers", quantity(values["review_triggers"])),
           ("Diagnostic-only transactions", quantity(values["diagnostic_only"]))], columns=5)
    st.subheader("Control outcomes")
    st.caption("Coverage and per-control rates below use the whole selected audit run. Charts use the active filters.")
    display_table(control_results(connection, scope))
    left, right = st.columns(2)
    with left:
        chart_for(connection, scope, filters, "score", kind="bar", x="score", y="transactions", title="Risk score distribution")
    with right:
        chart_for(connection, scope, filters, "category", kind="bar", x="category", y="transactions",
                  color="category", title="Risk category distribution")
    left, right = st.columns(2)
    with left:
        chart_for(connection, scope, filters, "type_risk", kind="bar", x="transaction_type", y="transactions",
                  color="category", title="Risk by transaction type")
    with right:
        chart_for(connection, scope, filters, "hour_risk", kind="line", x="simulation_hour", y="transactions",
                  color="category", title="Hourly risk")
    left, right = st.columns(2)
    with left:
        chart_for(connection, scope, filters, "controls", kind="bar", x="rule_id", y="flagged",
                  color="classification", title="Unique transactions flagged per control")
    with right:
        overlap = breakdown(connection, scope, filters, "overlap")
        for row in overlap:
            row["coverage"] = f"{row['review_rules']} review · {row['diagnostic_rules']} diagnostic"
        chart(overlap, kind="bar", x="coverage", y="transactions", title="Rule overlap")
    st.subheader("Reconciliation diagnostics")
    display_table(breakdown(connection, scope, filters, "diagnostics"))
    st.caption("Type and leg findings can overlap on one transaction. Residuals are diagnostic observations.")
