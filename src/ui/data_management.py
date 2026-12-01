"""Data catalog and the staged CSV/XLSX upload workflow."""

import json

import streamlit as st

from src.etl import DEFAULT_REPORTS
from src.etl_validation import OPTIONAL, REQUIRED
from src.ui.components import display_table, header, invalidate, scope_line, writes_allowed
from src.workspace_actions import inspect_upload, upload_signature, upload_state, uploaded_file, validate_or_load


def render(engine, connection, scope, dataset, datasets):
    header("Data Management", "Inspect dataset lineage and validate new transaction files before loading.")
    scope_line(scope, dataset)
    mode = st.radio("Data workflow", ["Explore datasets", "Upload a file"], horizontal=True)
    if mode == "Explore datasets":
        display_table(datasets, hide=("created_at",))
        st.caption("The demo uses simulated PaySim data. Uploaded files have their own dataset identity.")
        return
    file = st.file_uploader("Transaction file", type=["csv", "xlsx"])
    st.caption("UTF-8 CSV or the first XLSX sheet. Up to 20 MiB and 50,000 data rows. Use text cells for IDs.")
    if file is None:
        return
    content = file.getvalue()
    with uploaded_file(file.name, content) as path:
        headers, preview, found = inspect_upload(path)
    st.write(f"{found:,} input rows · showing up to 12")
    display_table(preview)
    already = upload_state(connection, content)
    if already:
        st.warning("These exact file bytes already belong to a loaded dataset. Duplicate ingestion is blocked.")
        display_table(already)
    st.subheader("Column mapping")
    left, right = st.columns(2)
    mapping = {}
    upload_key = upload_signature(content, {})[:12]
    for fields, pane, mandatory in ((REQUIRED, left, True), (OPTIONAL, right, False)):
        pane.caption("Required fields" if mandatory else "Optional fields")
        for field in fields:
            selection = pane.selectbox(field.replace("_", " ").title(), [None, *headers],
                                       key=f"mapping_{upload_key}_{field}",
                                       index=headers.index(field) + 1 if field in headers else 0,
                                       format_func=lambda value: value or "Choose a column")
            if selection:
                mapping[field] = selection
    signature = upload_signature(content, mapping)
    if st.button("Validate file and mapping", type="primary", disabled=not set(REQUIRED) <= set(mapping)):
        with st.spinner("Validating the file and checking each record…"):
            report = validate_or_load(file.name, content, mapping)
        st.session_state["validated_upload"] = (signature, report)
    validated = st.session_state.get("validated_upload")
    if not validated or validated[0] != signature:
        return
    report = validated[1]
    stats = ("status", "input_rows", "valid_rows", "rejected_rows", "duplicate_rows")
    display_table([{key: report[key] for key in stats}])
    if report["status"] == "failed":
        st.error(report.get("error", "Validation failed."))
        return
    if report["issue_counts"]:
        st.warning("Rejected or duplicate rows will be quarantined.")
        display_table([{"issue": key, "count": count} for key, count in report["issue_counts"].items()])
        quarantine = DEFAULT_REPORTS / report["run_id"] / "quarantine.jsonl"
        with quarantine.open(encoding="utf-8") as stream:
            from itertools import islice
            display_table([json.loads(line) for line in islice(stream, 12)],
                          hide=("issue_id",))
    st.caption("PaySim calibration and balance directions are restricted to PaySim. For an upload, configure fixed amount thresholds and map time fields to enable temporal controls when appropriate.")
    confirm = st.checkbox("Confirm ingestion of accepted rows into PostgreSQL", key=f"confirm_{signature[:12]}")
    if st.button("Ingest validated file", disabled=not confirm or bool(already) or not writes_allowed()
                 or not report["valid_rows"]):
        with st.spinner("Loading accepted rows in a database transaction…"):
            loaded = validate_or_load(file.name, content, mapping, engine=engine)
        if loaded["status"] not in {"loaded", "skipped"}:
            st.error(loaded.get("error", "The database load failed."))
            return
        st.session_state["next_dataset"] = loaded["dataset_id"]
        st.session_state["app_notice"] = f"{loaded['inserted_rows']:,} rows inserted. Use Audit Configuration to continue."
        invalidate()
        st.rerun()
