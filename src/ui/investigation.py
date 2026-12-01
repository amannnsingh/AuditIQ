"""Scoped queue, transaction evidence and persistent investigation forms."""

import streamlit as st

from src.investigations import PRIORITIES, RESOLUTIONS, STATUSES, create_case, get_case, history, update_case
from src.risk_config import fingerprint
from src.ui.components import cards, display_table, filter_panel, header, invalidate, nice, queue_filters, scope_line, writes_allowed
from src.workspace import queue, transaction_detail

PAGE_SIZE = 25


def render(engine, connection, scope, dataset, _datasets):
    header("Investigation Workspace", "Inspect evidence, assign a reviewer, and keep a chronological case history.")
    scope_line(scope, dataset)
    if not scope or not scope.scoring_id:
        st.info("Select a scoring run for this dataset to open the investigation queue.")
        return
    filters = filter_panel(connection, scope, dataset, "investigation")
    filters = queue_filters(filters, "investigation_queue")
    left, right = st.columns(2)
    mode = left.radio("Queue", ["High priority", "Weighted review", "Diagnostics only", "All scored"], horizontal=True)
    order = right.selectbox("Sort", ["Highest score", "Largest amount", "Earliest hour", "Source row"])
    query_identity = fingerprint([scope.scoring_id, vars(filters), mode, order])
    if st.session_state.get("investigation_query") != query_identity:
        st.session_state["investigation_query"] = query_identity
        st.session_state["investigation_page"] = 0
    page = st.session_state.get("investigation_page", 0)
    listing = queue(connection, scope, filters, mode=mode, sort=order, page=page, limit=PAGE_SIZE)
    matched = listing[0]["matched"] if listing else 0
    if not listing:
        st.info("No transactions match this queue and filters.")
        return
    display_table(listing, height=360, hide=("matched", "case_id", "diagnostic_rules", "currency"))
    before, middle, after = st.columns([1, 3, 1])
    if before.button("Previous page", disabled=page == 0):
        st.session_state["investigation_page"] = page - 1
        st.rerun()
    middle.caption(f"Rows {page * PAGE_SIZE + 1:,}–{page * PAGE_SIZE + len(listing):,} of {matched:,}")
    if after.button("Next page", disabled=(page + 1) * PAGE_SIZE >= matched):
        st.session_state["investigation_page"] = page + 1
        st.rerun()
    source = st.selectbox("Inspect source row", [row["source_row_id"] for row in listing],
                          key=f"inspect_{query_identity[:10]}_{page}")
    item = transaction_detail(connection, scope, source)
    st.subheader(f"Transaction {source}")
    display_table([item["transaction"]] if item["transaction"] else [], hide=("dataset_id",))
    risk = item["score"]
    if risk:
        cards([("Risk score", risk["final_score"]), ("Category", nice(risk["category"])),
               ("Amount cap adjustment", risk["amount_cap_adjustment"]), ("Overall cap adjustment", risk["overall_cap_adjustment"])])
        st.write(risk["explanation"])
        display_table([{"control": rule, "points": points, "evaluated": rule in risk["evaluated_rules"],
                        "applicable": rule in risk["applicable_rules"]}
                       for rule, points in sorted(risk["contributions"].items())])
    st.subheader("Audit evidence")
    if not item["findings"]:
        st.caption("This run recorded no findings for the selected transaction.")
    for finding in item["findings"]:
        with st.expander(f"{finding['rule_id']} · {nice(finding['finding_key'])} · {nice(finding['classification'])}"):
            st.write(finding["explanation"])
            display_table([{key: finding[key] for key in ("observed_value", "expected_value", "threshold")}])
            st.json(finding["evidence"], expanded=False)
    st.subheader("Investigation case")
    case = get_case(connection, scope, source)
    if case is None:
        with st.form(f"new_case_{scope.scoring_id}_{source}"):
            reviewer = st.text_input("Reviewer display name", max_chars=80)
            priority = st.selectbox("Priority", PRIORITIES, index=2 if risk and risk["final_score"] >= 40 else 1)
            note = st.text_area("Initial note", max_chars=4000)
            if st.form_submit_button("Create case", type="primary", disabled=not writes_allowed()):
                create_case(engine, scope, source, reviewer, priority, note)
                st.session_state["app_notice"] = "Investigation case created."
                invalidate()
                st.rerun()
        return
    st.caption(f"Case {case['case_id']} · {case['status']} · version {case['version']}")
    with st.form(f"update_case_{case['case_id']}_{case['version']}"):
        reviewer = st.text_input("Reviewer display name", case["reviewer"], max_chars=80)
        left, middle, right = st.columns(3)
        priority = left.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(case["priority"]))
        status = middle.selectbox("Status", STATUSES, index=STATUSES.index(case["status"]))
        resolution = right.selectbox("Resolution category", [None, *RESOLUTIONS],
                                     index=([None, *RESOLUTIONS]).index(case["resolution"]),
                                     format_func=lambda value: value or "No resolution")
        note = st.text_area("Add a note", max_chars=4000)
        if st.form_submit_button("Save case update", type="primary", disabled=not writes_allowed()):
            changed = update_case(engine, scope, case["case_id"], case["version"], reviewer,
                                  priority, status, resolution, note)
            if changed:
                st.session_state["app_notice"] = "Case changes saved to PostgreSQL."
                invalidate()
                st.rerun()
            st.info("There are no changes to save.")
    st.subheader("Investigation history")
    display_table(history(connection, scope, case["case_id"]), height=360)
