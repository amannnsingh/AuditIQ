"""Bounded report generation and native local downloads."""

import streamlit as st

from src.ui.components import display_table, filter_panel, header, queue_filters, scope_line
from src.workspace import (
    MAX_EXPORT, Filters, Scope, breakdown, control_results, evaluation_metrics, frozen_evaluations, queue, rows, scoped,
)
from src.workspace_exports import audit_html, files, metadata

REPORT_NAMES = (
    "Filtered transaction summary", "Data quality report", "Audit run summary", "Audit exception details",
    "Risk score summary", "Investigation queue", "Investigation event history", "Holdout evaluation metrics",
)


def report_rows(connection, scope, filters, name, queue_mode="All scored"):
    query, params = scoped(scope, filters)
    if name == "Filtered transaction summary":
        return breakdown(connection, scope, filters, "type")
    if name == "Data quality report":
        return rows(connection, """
            WITH loads AS (
                SELECT run_id, started_at, status, valid_rows, rejected_rows, duplicate_rows,
                       inserted_rows, duration_seconds FROM etl_runs WHERE dataset_id = :dataset_id
                ORDER BY started_at DESC LIMIT 100
            )
            SELECT loads.*, q.field, q.reason, q.severity, q.issue_count
            FROM loads LEFT JOIN data_quality_issue_summary q USING (run_id)
            ORDER BY loads.started_at DESC, q.issue_count DESC NULLS LAST LIMIT 5001
        """, params)
    if name == "Audit run summary":
        return control_results(connection, scope)
    if name == "Risk score summary":
        return [
            {"group": group, "value": row[key], "transactions": row["transactions"]}
            for group, key in (("Risk category", "category"), ("Final score", "score"))
            for row in breakdown(connection, scope, filters, key)
        ]
    if name == "Investigation queue":
        return queue(connection, scope, filters, mode=queue_mode, limit=MAX_EXPORT)
    if name == "Audit exception details":
        return rows(connection, f"""
            WITH selected AS ({query})
            SELECT e.source_row_id, s.simulation_hour, s.transaction_type, s.amount, s.currency,
                   e.rule_id, e.finding_key, e.classification, e.observed_value, e.expected_value,
                   e.threshold, e.explanation, e.evidence
            FROM audit_exceptions e JOIN selected s USING (dataset_id, source_row_id)
            WHERE e.run_id = CAST(:audit_id AS uuid)
            ORDER BY e.rule_id, e.source_row_id, e.finding_key LIMIT 5001
        """, params)
    return rows(connection, f"""
        WITH selected AS ({query})
        SELECT e.case_id, s.source_row_id, e.event_id, e.event_type, e.reviewer, e.created_at, e.note, e.details
        FROM investigation_events e JOIN selected s USING (case_id)
        ORDER BY e.event_id DESC LIMIT 5001
    """, params)


def render(_engine, connection, scope, dataset, _datasets):
    header("Reports and Exports", "Generate scoped evidence files with a provenance record.")
    scope_line(scope, dataset)
    name = st.selectbox("Report", REPORT_NAMES)
    queue_mode = "All scored"
    if name == "Holdout evaluation metrics":
        available = {row["evaluation_run_id"]: row for row in frozen_evaluations(connection)}
        if not available:
            st.info("No frozen evaluations are available.")
            return
        selected = st.selectbox("Frozen evaluation", list(available), format_func=str)
        run = available[selected]
        report_scope = Scope(run["dataset_id"], run["audit_run_id"], run["scoring_run_id"], run["configuration_version"])
        filters = Filters()
        st.caption("This export uses the frozen evaluation population. Transaction-level simulator labels are excluded.")
    elif scope:
        report_scope = scope
        filters = filter_panel(connection, scope, dataset, "export")
        if name in ("Audit exception details", "Investigation queue", "Investigation event history"):
            filters = queue_filters(filters, "export_filters")
        if name == "Investigation queue":
            queue_mode = st.selectbox("Queue mode", ["All scored", "High priority", "Weighted review", "Diagnostics only"])
        if name in ("Audit run summary", "Data quality report"):
            filters = Filters()
            st.caption("This report uses the whole selected audit run or dataset.")
    else:
        st.info("Select a dataset to generate this report.")
        return
    report_key = (name, report_scope, filters, queue_mode, st.session_state.get("data_revision", 0))
    if st.button("Prepare report", type="primary"):
        if name == "Holdout evaluation metrics":
            result = [{"segment": family, "metric_key": key, **values}
                      for family, block in evaluation_metrics(connection, selected).items()
                      for key, values in block.items()]
        else:
            result = report_rows(connection, scope, filters, name, queue_mode)
        if len(result) > MAX_EXPORT or (name == "Investigation queue" and result and result[0]["matched"] > MAX_EXPORT):
            raise ValueError(f"This report exceeds {MAX_EXPORT:,} rows. Narrow the filters.")
        provenance = metadata(report_scope, filters, name)
        if name == "Investigation queue":
            provenance["queue_mode"] = queue_mode
        if name == "Holdout evaluation metrics":
            provenance["evaluation_id"] = selected
            provenance["prediction_fingerprint"] = run["prediction_fingerprint"]
        if name == "Audit run summary":
            ids = rows(connection, """
                SELECT run_id, status, started_at, ended_at, duration_seconds, total_transactions,
                       transactions_evaluated, unique_flagged, total_exceptions, configuration_snapshot
                FROM audit_run_summary WHERE dataset_id = :dataset_id AND run_id = CAST(:audit_id AS uuid)
            """, {"dataset_id": scope.dataset_id, "audit_id": scope.audit_id})
            if ids:
                provenance.update(ids[0])
        csv_content, xlsx_content = files(result, provenance)
        as_html = audit_html(result, provenance) if name == "Audit run summary" else None
        st.session_state["prepared_report"] = (report_key, csv_content, xlsx_content, as_html, result[:12], len(result))
    prepared = st.session_state.get("prepared_report")
    if not prepared or prepared[0] != report_key:
        return
    _, csv_content, workbook, html_content, preview, count = prepared
    st.caption(f"{count:,} rows in the prepared report. CSV includes provenance columns. XLSX has a separate Provenance sheet.")
    display_table(preview)
    basename = "audit-iq-" + name.lower().replace(" ", "-")
    a, b, c = st.columns(3)
    a.download_button("Download CSV", csv_content, file_name=f"{basename}.csv", mime="text/csv", on_click="ignore")
    b.download_button("Download XLSX", workbook, file_name=f"{basename}.xlsx", on_click="ignore",
                      mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if html_content:
        c.download_button("Download HTML", html_content, file_name=f"{basename}.html", mime="text/html", on_click="ignore")
