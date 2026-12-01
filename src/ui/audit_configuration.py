"""Audit and risk configuration forms backed by the versioned rule engines."""

from copy import deepcopy
from decimal import Decimal

import streamlit as st

from src.audit_rules import RULES
from src.risk_config import DEFAULT_CONFIGURATION, fingerprint
from src.ui.components import amount, display_table, format_id, header, invalidate, scope_line, writes_allowed
from src.workspace import calibration_choices, control_results, options, rows
from src.workspace_actions import applicability, audit_policy, execute_audit, execute_scoring


def fixed_thresholds(value):
    result = {}
    for line in value.splitlines():
        if not line.strip():
            continue
        kind, divider, amount_value = line.partition("=")
        kind = kind.strip().upper()
        if not divider or not kind or not amount_value.strip() or kind in result:
            raise ValueError("Enter one unique TYPE=amount per line.")
        result[kind] = amount_value.strip()
    return result


def render(engine, connection, scope, dataset, _datasets):
    header("Audit Configuration", "Validate controls, run an audit, and save a separate risk scoring run.")
    scope_line(scope, dataset)
    if not scope:
        return
    if dataset["purpose"] == "Holdout":
        st.info("The holdout is frozen. Select Development or an uploaded dataset to run an audit or calculate new scores.")
        if scope.audit_id:
            display_table(control_results(connection, scope))
        return
    if not writes_allowed():
        st.info("This session is configured as read-only.")
    info = applicability(connection, scope.dataset_id)
    pay = info["source_kind"] == "paysim"
    kinds = sorted({row["transaction_type"] for row in options(connection, scope)})
    st.caption(f"{info['rows']:,} records · {info['with_hour']:,} with an hour · "
               f"{info['with_sender_balances']:,} with paired sender balances · "
               f"{info['longest_history']} consecutive observed hours")
    profiles = {row["profile_id"]: row for row in calibration_choices(connection)} if pay else {}
    profile = st.selectbox("Frozen calibration profile", [*profiles, None],
                           format_func=lambda key: (
                               f"{format_id(key)} · hours {profiles[key]['start_hour']}–{profiles[key]['end_hour']}"
                               if key else "No calibrated thresholds"
                           ), key=f"calibration_{scope.dataset_id}")
    if profile and str(profiles[profile]["dataset_id"]) == str(scope.dataset_id):
        st.warning("This dataset supplied the calibration profile. Results on it are not independent evaluation.")
    if profile:
        with st.expander("Frozen PaySim thresholds"):
            display_table(rows(connection, """
                SELECT transaction_type, sample_count, p99, q1, q3, iqr, upper_fence
                FROM calibration_thresholds WHERE profile_id = :id ORDER BY transaction_type
            """, {"id": profile}))
    else:
        st.info("Supply fixed thresholds for R02 and R04. Missing thresholds leave those records outside the control.")
    form_key = f"controls_{scope.dataset_id}"
    with st.form(form_key):
        st.subheader("Audit controls")
        r1 = st.checkbox("R01 · Potential duplicates", value=bool(info["with_hour"]))
        matching = st.multiselect("R01 matching fields", list(RULES["R01"].required),
                                  default=list(RULES["R01"].required), format_func=lambda name: name.replace("_", " "))
        r2 = st.checkbox("R02 · High-value transactions", value=bool(profile))
        f2 = st.text_area("R02 fixed threshold overrides", help="One TYPE=amount per line.", height=82)
        r3 = st.checkbox("R03 · Balance reconciliation", value=pay, disabled=not pay)
        tolerance = st.text_input("R03 numeric tolerance", "0.01", disabled=not pay)
        st.caption("PaySim customer origin legs follow the documented direction. Only customer TRANSFER destinations are reconciled. Merchant balances are unavailable.")
        r4 = st.checkbox("R04 · Unusual transaction amounts", value=bool(profile))
        multiplier = st.text_input("R04 IQR multiplier", "2.0")
        f4 = st.text_area("R04 fixed threshold overrides", help="One TYPE=amount per line.", height=82)
        r5 = st.checkbox("R05 · Repeated aggregate payments", value=False, disabled=not info["with_hour"])
        st.caption("R05 groups by sender, receiver, and currency, using complete observed simulation hours.")
        left, center, right = st.columns(3)
        width = left.number_input("Monitoring window (hours)", min_value=1, max_value=8760, value=24)
        count = center.number_input("Minimum payments", min_value=2, max_value=10000, value=3)
        payment_types = right.multiselect("R05 transaction types", kinds, default=["PAYMENT"] if "PAYMENT" in kinds else kinds[:1])
        left, right = st.columns(2)
        individual = left.text_input("Minimum individual amount", "0")
        aggregate = right.text_input("Aggregate amount threshold")
        validated = st.form_submit_button("Validate configuration")
        execute = st.form_submit_button("Run audit", type="primary", disabled=not writes_allowed())
    if validated or execute:
        overrides = {
            "R01": {"enabled": r1, "match_fields": matching},
            "R02": {"enabled": r2, "fixed_thresholds": fixed_thresholds(f2)},
            "R03": {"enabled": r3 and pay, "tolerance": tolerance},
            "R04": {"enabled": r4, "multiplier": multiplier, "fixed_thresholds": fixed_thresholds(f4)},
            "R05": {"enabled": r5 and bool(info["with_hour"]), "window_hours": width, "minimum_count": count,
                    "individual_threshold": individual, "aggregate_threshold": aggregate.strip() or None,
                    "transaction_types": payment_types or ["PAYMENT"]},
        }
        settings, _ = audit_policy(connection, scope.dataset_id, profile, overrides)
        if not any(item["enabled"] for item in settings.values()):
            raise ValueError("Enable at least one control before running an audit.")
        if r1 and "simulation_hour" in matching and info["with_hour"] < info["rows"]:
            st.warning("R01 will skip rows without a simulation hour under these matching fields.")
        if not pay:
            st.caption("R03 is disabled for uploads because PaySim posting directions do not apply.")
        if r5 and (width > info["longest_history"] or not aggregate.strip()):
            st.warning("R05 will be not applicable without a complete window and an aggregate threshold.")
        if not profile and any(settings[key]["enabled"] and not settings[key]["fixed_thresholds"] for key in ("R02", "R04")):
            st.warning("An enabled amount control has no calibration or fixed thresholds.")
        if validated:
            st.success("Configuration is valid. The applicability checks above apply to this dataset.")
        if execute:
            ticket = fingerprint([scope.dataset_id, profile, settings])
            if st.session_state.get("audit_execution_ticket") == ticket:
                st.info("This configuration already ran in this session. View the selected run below.")
            else:
                with st.spinner("Executing the versioned controls and saving findings…"):
                    result = execute_audit(engine, scope.dataset_id, profile, overrides)
                if result["status"] != "completed":
                    st.error(f"Audit {format_id(result['run_id'])} failed. Review its status in the CLI.")
                else:
                    st.session_state["audit_execution_ticket"] = ticket
                    st.session_state["next_audit"] = str(result["run_id"])
                    st.session_state["app_notice"] = f"Audit completed with {result['total_exceptions']:,} findings."
                    invalidate()
                    st.rerun()
    st.subheader("Risk scoring")
    if not scope.audit_id:
        st.info("Select a completed audit run before calculating scores.")
        return
    with st.form(f"weights_{scope.audit_id}"):
        config = deepcopy(DEFAULT_CONFIGURATION)
        config["version"] = st.text_input("Scoring configuration version", "risk-local-v1")
        slots = st.columns(5)
        for slot, (rule, points) in zip(slots, config["weights"].items(), strict=True):
            config["weights"][rule] = slot.number_input(f"{rule} weight", 0, 100, points, disabled=rule == "R03")
        left, right = st.columns(2)
        config["amount_group_cap"] = left.number_input("Combined R02/R04 cap", 1, 100, 40)
        config["overall_cap"] = right.number_input("Overall score cap", 1, 100, 100)
        score = st.form_submit_button("Calculate risk scores", type="primary", disabled=not writes_allowed())
    if score:
        ticket = fingerprint([scope.audit_id, config])
        if st.session_state.get("scoring_execution_ticket") == ticket:
            st.info("This scoring configuration already ran in this session.")
        else:
            with st.spinner("Checking audit evidence and persisting explainable scores…"):
                result = execute_scoring(engine, scope.audit_id, config)
            st.session_state["scoring_execution_ticket"] = ticket
            st.session_state["next_score"] = str(result["scoring_run_id"])
            st.session_state["app_notice"] = f"Scoring completed for {result['rows']:,} transactions."
            invalidate()
            st.rerun()
    st.subheader("Selected audit results")
    if "risk_monitor_page" in st.session_state:
        st.page_link(st.session_state["risk_monitor_page"], label="View results")
    display_table(control_results(connection, scope))
