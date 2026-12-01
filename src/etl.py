"""Reusable extract, validate, transform, load and verify pipeline."""

from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy.exc import SQLAlchemyError

from src import database as db
from src.etl_validation import (
    InputError, PAYSIM_MAPPING, PAYSIM_TYPES, REQUIRED, batches, evaluation_records, file_hash, scan,
)

DEFAULT_SOURCE = db.ROOT / "data/processed/working_transactions.csv"
DEFAULT_LABELS = db.ROOT / "data/processed/working_evaluation_labels.csv"
DEFAULT_REPORTS = db.ROOT / "data/reports"
COUNT_KEYS = (
    "input_rows", "valid_rows", "rejected_rows", "duplicate_rows", "inserted_rows", "skipped_rows",
    "evaluation_rows", "is_fraud_positive", "is_flagged_fraud_positive", "evaluation_quarantined_rows",
)


def finalize(summary, status, started, *, error_code=None):
    summary.update(
        status=status, ended_at=datetime.now(timezone.utc), duration_seconds=perf_counter() - started,
        inserted_rows=summary["valid_rows"] if status == "loaded" else 0,
        skipped_rows=0 if status == "loaded" else summary["valid_rows"],
        error_code=error_code,
    )
    if summary["input_rows"] != sum(summary[key] for key in ("valid_rows", "rejected_rows", "duplicate_rows")):
        raise RuntimeError("Input row counts do not reconcile.")


def write_reports(output, summary, issue_counts):
    fraud_rate = (
        summary["is_fraud_positive"] / summary["evaluation_rows"]
        if summary["evaluation_rows"] else None
    )
    report = dict(summary, fraud_prevalence=fraud_rate, issue_counts=dict(issue_counts))
    (output / "summary.json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    lines = [
        "# ETL data quality report", "",
        "| Measure | Result |", "| --- | --- |",
        *[f"| {key.replace('_', ' ').title()} | {summary[key]} |"
          for key in ("run_id", "dataset_id", "status", "duration_seconds", *COUNT_KEYS)],
        f"| Fraud prevalence | {fraud_rate:.6%} |" if fraud_rate is not None else "| Fraud prevalence | Unavailable |",
        "", "Source records with invalid values or exact duplicates appear in the local quarantine file.",
        "Issue totals count individual failures. One source record can have multiple issues.",
    ]
    if summary["status"] == "skipped":
        lines += ["", "Counts come from the prior load. Its run folder contains the original quarantine report."]
    if summary["status"] == "failed":
        lines += ["", "Counts reflect rows classified before failure. This run committed zero transaction rows."]
    if summary.get("error"):
        lines += ["", f"Failure ({summary['error_code']})", "", summary["error"]]
    lines += ["", "## Issues", ""]
    lines += [f"- {key} ({count:,})" for key, count in sorted(issue_counts.items())]
    if not issue_counts:
        lines += ["No issues recorded in this run."]
    (output / "data_quality.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def run_pipeline(source, *, labels=None, mapping=None, paysim=False, features_only=False, allowed_types=None, engine=None,
                 reports=DEFAULT_REPORTS, batch_size=2000):
    if batch_size <= 0:
        raise ValueError("Batch size must be positive.")
    if features_only and (not paysim or labels is not None):
        raise ValueError("Features-only extraction requires PaySim and no label sidecar.")
    if paysim and labels is None and not features_only:
        raise ValueError("PaySim requires its separate evaluation CSV.")
    if labels is not None and labels.suffix.lower() != ".csv":
        raise ValueError("Evaluation labels must be supplied as a CSV.")
    if mapping is None:
        mapping = PAYSIM_MAPPING if paysim else {field: field for field in REQUIRED}
    if paysim and not {"source_row_id", "simulation_hour"}.issubset(mapping):
        raise ValueError("PaySim requires source row ID and simulation hour mappings.")
    if paysim and allowed_types is not None:
        raise ValueError("PaySim uses its published transaction categories.")
    if paysim:
        allowed_types = PAYSIM_TYPES
    elif allowed_types is not None:
        allowed_types = frozenset(value.strip().upper() for value in allowed_types)
    started = perf_counter()
    started_at = datetime.now(timezone.utc)
    source_hash = file_hash(source)
    dataset_id = uuid5(NAMESPACE_URL, f"audit-iq:sha256:{source_hash}").hex
    dataset = {
        "dataset_id": dataset_id, "source_sha256": source_hash, "source_filename": source.name,
        "source_kind": "paysim" if paysim else "upload", "mapping": mapping,
        "allowed_types": sorted(allowed_types) if allowed_types is not None else None,
        "evaluation_sha256": file_hash(labels) if labels is not None else None,
    }
    summary = dict(dataset, run_id=uuid4().hex, started_at=started_at)
    summary.update(dict.fromkeys(COUNT_KEYS, 0))
    output = reports / summary["run_id"]
    output.mkdir(parents=True, exist_ok=False)
    issue_counts = Counter()
    registered = False
    try:
        with (output / "quarantine.jsonl").open("w", encoding="utf-8") as quarantine:
            if engine is None:
                process_records(None, source, labels, mapping, allowed_types, paysim, batch_size,
                                quarantine, issue_counts, summary)
                finalize(summary, "validated", started)
            else:
                db.register_run(engine, dataset, summary)
                registered = True
                with engine.begin() as connection:
                    prior = db.lock_dataset(connection, dataset)
                    if prior is None:
                        process_records(connection, source, labels, mapping, allowed_types, paysim, batch_size,
                                        quarantine, issue_counts, summary)
                        finalize(summary, "loaded", started)
                    else:
                        summary.update(prior)
                        summary.update(db.evaluation_summary(connection, dataset_id))
                        finalize(summary, "skipped", started)
                    db.finish_run(connection, summary)
    except Exception as exc:
        code = type(exc).__name__
        finalize(summary, "failed", started, error_code=code)
        summary["error"] = (
            str(exc) if isinstance(exc, (InputError, ValueError)) else
            "PostgreSQL operation failed. Check server availability, schema initialization and permissions."
            if isinstance(exc, SQLAlchemyError) else "Pipeline stopped during extract, load or verification."
        )
        if registered:
            try:
                with engine.begin() as connection:
                    db.finish_run(connection, summary)
            except SQLAlchemyError:
                summary["error"] += " The database run status could not be updated."
    return write_reports(output, summary, issue_counts)


def process_records(connection, source, labels, mapping, allowed_types, paysim, size, quarantine, counts, run):
    outcomes = {} if labels is not None else None
    dataset_id, run_id = run["dataset_id"], run["run_id"]
    records = scan(source, mapping, allowed_types, paysim, run, outcomes)
    for batch in batches(records, size):
        transactions, issues = [], []
        for transaction, row_issues in batch:
            if transaction is not None:
                transactions.append(dict(transaction, dataset_id=dataset_id, run_id=run_id))
            for issue in row_issues:
                counts[f"{issue['field']}: {issue['reason']}"] += 1
                quarantine.write(json.dumps(issue) + "\n")
                raw = issue["raw_record"]
                issues.append(dict(issue, dataset_id=dataset_id, run_id=run_id,
                                   raw_record=json.dumps(raw) if raw is not None else None))
        if connection is not None:
            db.insert_batch(connection, "transactions", db.TRANSACTION_FIELDS, transactions)
            db.insert_batch(connection, "data_quality_issues", db.ISSUE_FIELDS, issues)
    if labels is not None:
        for batch in batches(evaluation_records(labels, outcomes, run), size):
            if connection is not None:
                db.insert_batch(
                    connection, "evaluation_labels", db.LABEL_FIELDS,
                    [dict(label, dataset_id=dataset_id) for label in batch],
                )
    if file_hash(source) != run["source_sha256"] or (
        labels is not None and file_hash(labels) != run["evaluation_sha256"]
    ):
        raise InputError("An input file changed during ETL. Retry with immutable inputs.")
    if connection is not None:
        db.verify_load(connection, run, sum(counts.values()), verify_evaluation=labels is not None)
