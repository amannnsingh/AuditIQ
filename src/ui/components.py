"""Native Streamlit controls, shared selection and chart styling."""

from dataclasses import replace
import html
import os
from uuid import UUID

import pandas as pd
import plotly.express as px
import streamlit as st

from src.database import database_engine
from src.workspace import Filters, audits, breakdown, catalog, metrics, options, resolve_scope, scoring_runs

NAVY = "#12233B"
TEAL = "#0F766E"
SLATE = "#54708C"
AMBER = "#A86308"
RED = "#B63244"
COLORS = [TEAL, NAVY, "#396689", AMBER, "#727F9A", RED]
RISK_COLORS = {"no_review_trigger": SLATE, "not_evaluated": "#67758A", "low": TEAL,
               "medium": AMBER, "high": RED, "critical": "#7C1834"}
CATEGORIES = ["no_review_trigger", "not_evaluated", "low", "medium", "high", "critical"]


def format_id(value):
    return str(value)[:8] if value else "None"


def nice(value):
    return str(value).replace("_", " ").title()


def quantity(value):
    return f"{value:,}" if value is not None else "—"


def amount(value):
    return f"{value:,.2f}" if value is not None else "—"


def compact_amount(value):
    if value is None:
        return "—"
    for scale, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if abs(value) >= scale:
            return f"{value / scale:.2f}{suffix}"
    return amount(value)


def percentage(value):
    return f"{value:.2%}" if value is not None else "—"


def writes_allowed():
    return os.getenv("AUDITIQ_READ_ONLY", "").lower() not in {"1", "true", "yes"}


def invalidate():
    demo_metrics.clear()
    st.session_state["data_revision"] = st.session_state.get("data_revision", 0) + 1


@st.cache_data(ttl=45, max_entries=24, show_spinner=False)
def demo_metrics(scope, filters, revision):
    # Only simulated demo aggregates are cached. No user-upload records or cases enter this function.
    engine = database_engine()
    try:
        with engine.connect() as connection:
            return metrics(connection, scope, filters)
    finally:
        engine.dispose()


def select_scope(connection):
    datasets = catalog(connection)
    if not datasets:
        st.sidebar.info("No datasets are loaded.")
        return None, None, datasets
    index = {str(item["dataset_id"]): item for item in datasets}
    current = st.session_state.get("context_dataset", st.session_state.get("active_dataset"))
    default = next((key for key, item in index.items() if item["purpose"] == "Holdout"), next(iter(index)))
    next_dataset = st.session_state.pop("next_dataset", None)
    if next_dataset is not None:
        next_dataset = str(UUID(str(next_dataset)))
    if next_dataset in index:
        current = next_dataset
    if current not in index:
        current = default
    if st.session_state.get("context_dataset") != current:
        st.session_state["context_dataset"] = current
    dataset_id = st.sidebar.selectbox(
        "Dataset", list(index), key="context_dataset",
        format_func=lambda key: (
            index[key]["purpose"]
            if index[key]["purpose"] in {"Development", "Calibration", "Holdout"}
            else f"{index[key]['source_filename']} · {format_id(key)}"
        ),
    )
    active_changed = st.session_state.get("active_dataset") != dataset_id
    st.session_state["active_dataset"] = dataset_id
    audit_index = {str(item["run_id"]): item for item in audits(connection, dataset_id)}
    if active_changed or st.session_state.get("context_audit") not in [None, *audit_index]:
        st.session_state["context_audit"] = next(iter(audit_index), None)
    if "next_audit" in st.session_state:
        next_audit = st.session_state.pop("next_audit")
        if next_audit in audit_index:
            st.session_state["context_audit"] = next_audit
    audit_id = st.sidebar.selectbox("Audit run", [*audit_index, None], key="context_audit",
                                   format_func=lambda key: format_id(key))
    score_index = {str(item["scoring_run_id"]): item for item in scoring_runs(connection, dataset_id, audit_id)}
    scope_changed = st.session_state.get("active_audit") != audit_id or active_changed
    st.session_state["active_audit"] = audit_id
    if scope_changed or st.session_state.get("context_score") not in [None, *score_index]:
        st.session_state["context_score"] = next(iter(score_index), None)
    if "next_score" in st.session_state:
        next_score = st.session_state.pop("next_score")
        if next_score in score_index:
            st.session_state["context_score"] = next_score
    score_id = st.sidebar.selectbox("Scoring run", [*score_index, None], key="context_score",
                                   format_func=lambda key: f"{format_id(key)} · {score_index[key]['configuration_version']}" if key else "None")
    scope = resolve_scope(connection, dataset_id, audit_id, score_id)
    audit_version = audit_index[audit_id]["configuration_snapshot"].get("schema_version") if audit_id else None
    st.sidebar.caption(f"Audit configuration · {f'v{audit_version}' if audit_version else 'None'} / "
                       f"Scoring · {scope.version or 'None'}")
    return scope, index[dataset_id], datasets


def scope_line(scope, dataset):
    if scope:
        label = dataset["purpose"] if dataset["purpose"] in {"Holdout", "Development", "Calibration"} else dataset["source_filename"]
        st.caption(f"{label} / Dataset {format_id(scope.dataset_id)} / Audit {format_id(scope.audit_id)} / "
                   f"Score {format_id(scope.scoring_id)} / {scope.version or 'No scoring configuration'}")


def header(title, description=None):
    st.title(title)
    if description:
        st.caption(description)


def hero(dataset):
    label = html.escape(dataset["purpose"])
    st.html(f"""
        <section style="background:#12233b;color:#f8fafc;padding:22px 28px;
                         border-left:5px solid #30b5a1;border-radius:10px;">
          <div style="color:#83e4d4;font-weight:700;font-size:.83rem;letter-spacing:.065em;">
            {label.upper()} · AUDIT WORKSPACE
          </div>
          <h1 style="margin:.25rem 0 0;color:#ffffff;padding:0;font-size:2rem;line-height:1.2;">Executive overview</h1>
          <p style="margin:.6rem 0 0;color:#e1eaf4;">Review financial activity, control findings, and the transactions that need an analyst.</p>
        </section>
    """)


def filter_panel(connection, scope, dataset, key):
    choices = options(connection, scope)
    types = sorted({item["transaction_type"] for item in choices})
    currencies = sorted({item["currency"] for item in choices})
    namespace = f"{key}_{scope.dataset_id}_{scope.scoring_id}"
    with st.expander("Filters", expanded=False):
        left, middle, right = st.columns(3)
        selected_types = left.multiselect("Transaction type", types, key=f"{namespace}_type")
        categories = middle.multiselect("Risk category", CATEGORIES, format_func=nice,
                                       disabled=not scope.scoring_id, key=f"{namespace}_category")
        currency = right.selectbox("Currency", [None, *currencies],
                                   format_func=lambda value: value or "All currencies", key=f"{namespace}_currency")
        first, last = dataset["first_hour"], dataset["last_hour"]
        bounds = None
        if first is not None and last > first:
            hours = st.slider("Simulation hour", int(first), int(last), (int(first), int(last)), key=f"{namespace}_hour")
            if hours != (first, last):
                bounds = hours
        elif first is not None:
            st.caption(f"Simulation hour {first}")
        else:
            st.caption("This dataset has no simulation hour field.")
    return Filters(tuple(selected_types), *(bounds or (None, None)), tuple(categories), currency)


def queue_filters(base, key):
    first, second, third = st.columns(3)
    transaction = first.text_input("Source row ID", key=f"{key}_row").strip()
    sender = second.text_input("Sender ID", key=f"{key}_sender").strip()
    receiver = third.text_input("Receiver ID", key=f"{key}_receiver").strip()
    a, b, c = st.columns(3)
    score = a.number_input("Minimum score", 0, 100, key=f"{key}_minimum")
    rule = b.selectbox("Triggered control", ["", "R01", "R02", "R03", "R04", "R05"],
                       format_func=lambda name: name or "Any control", key=f"{key}_rule")
    status = c.selectbox("Case status", ["", "No case", "New", "Under review", "Escalated", "Resolved"],
                         format_func=lambda name: name or "Any status", key=f"{key}_status")
    return replace(base, transaction=transaction, sender=sender, receiver=receiver, minimum_score=score,
                   rule=rule, case_status=status)


def cards(items, columns=4):
    for start in range(0, len(items), columns):
        slots = st.columns(columns)
        for slot, (name, value) in zip(slots, items[start:start + columns]):
            slot.metric(name, value, border=True)


def display_table(records, *, height="auto", hide=()):
    if not records:
        st.info("No records match this selection.")
        return
    frame = pd.DataFrame.from_records(records).drop(columns=list(hide), errors="ignore")
    frame.columns = [nice(col) for col in frame.columns]
    st.dataframe(frame, hide_index=True, width="stretch", height=height)


def chart(records, *, kind, x, y, color=None, title=None, horizontal=False):
    if not records:
        st.caption("No data for this chart.")
        return
    frame = pd.DataFrame.from_records(records)
    if y in frame:
        try:
            frame[y] = pd.to_numeric(frame[y])
        except (ValueError, TypeError):
            pass
    if horizontal:
        frame[x] = pd.to_numeric(frame[x])
    labels = {col: nice(col) for col in frame.columns}
    options = {"x": x, "y": y, "color": color, "labels": labels, "color_discrete_sequence": COLORS}
    if color == "category":
        options["color_discrete_map"] = RISK_COLORS
    if kind == "line":
        figure = px.line(frame, markers=True, **options)
    else:
        figure = px.bar(frame, orientation="h" if horizontal else "v", **options)
    plot(figure, title)


def plot(figure, title):
    figure.update_layout(template="plotly_white", title={"text": title, "x": 0.01},
                         margin={"l": 16, "r": 16, "t": 54, "b": 18}, height=335,
                         font={"family": "Segoe UI, Arial, sans-serif", "color": NAVY},
                         paper_bgcolor="white", plot_bgcolor="white",
                         legend={"orientation": "h", "y": -0.23, "title_text": ""})
    figure.update_xaxes(gridcolor="#E5EDF5", automargin=True)
    figure.update_yaxes(gridcolor="#E5EDF5", automargin=True)
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False, "displayModeBar": False})


def chart_for(connection, scope, filters, name, **options):
    chart(breakdown(connection, scope, filters, name), **options)
