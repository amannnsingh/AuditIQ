"""Execute audit controls and persist reports without reading evaluation labels."""

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.audit_calibration import create_calibration
from src.audit_rules import RULES, Outcome, configure, decimal_number
from src.calibration_window import REPORTS, peak_memory_bytes
from src.database import database_engine
from src.etl_validation import batches, file_hash
from src.etl import DEFAULT_SOURCE


def encoded(value):
    return json.dumps(value, default=str, allow_nan=False)


def get_dataset(connection, dataset_id):
    params = {"id": dataset_id} if dataset_id else {"digest": file_hash(DEFAULT_SOURCE)}
    lookup = "dataset_id = :id" if dataset_id else "source_sha256 = :digest"
    dataset = connection.execute(text(
        f"SELECT dataset_id, source_kind, source_filename FROM datasets WHERE {lookup}"
    ), params).mappings().one_or_none()
    if dataset is None:
        raise ValueError("Requested audit dataset does not exist.")
    return dataset


def load_context(connection, profile_id, dataset):
    result = {"profile_id": profile_id, "source_kind": dataset["source_kind"],
              "thresholds": {}, "minimum_sample": 1000, "calibration_currency": None}
    if profile_id is not None:
        profile = connection.execute(text("""
            SELECT options FROM calibration_profiles WHERE profile_id = :id AND frozen_at IS NOT NULL
        """), {"id": profile_id}).scalar_one_or_none()
        if profile is None:
            raise ValueError("Select an existing frozen calibration profile.")
        result.update(minimum_sample=profile["minimum_sample"], calibration_currency=profile["currency"])
        result["thresholds"] = {
            row["transaction_type"]: dict(row) for row in connection.execute(text(
                "SELECT * FROM calibration_thresholds WHERE profile_id = :id"
            ), {"id": profile_id}).mappings()
        }
    return result


def read_transactions(connection, dataset_id):
    return [dict(row) for row in connection.execute(text("""
        SELECT source_row_id, simulation_hour, transaction_type, currency, amount, sender_id, receiver_id,
               sender_opening_balance, sender_closing_balance, receiver_opening_balance, receiver_closing_balance
        FROM clean_transactions WHERE dataset_id = :dataset_id
        ORDER BY source_row_id COLLATE "C"
    """), {"dataset_id": dataset_id}).mappings()]


def write_findings(connection, findings, parameters):
    sql = text("""
        INSERT INTO audit_exceptions (
            run_id, dataset_id, source_row_id, rule_id, rule_version, finding_key,
            observed_value, expected_value, threshold, explanation, evidence, classification
        ) VALUES (
            :run_id, :dataset_id, :source_row_id, :rule_id, :rule_version, :finding_key,
            :observed_value, :expected_value, :threshold, :explanation, CAST(:evidence AS jsonb), :classification
        )
    """)
    records = (dict(parameters, **(vars(finding) | {"evidence": encoded(finding.evidence)})) for finding in findings)
    for batch in batches(records, 2000):
        connection.execute(sql, batch)


def insert_rule_result(connection, run_id, rule, outcome):
    connection.execute(text("""
        INSERT INTO audit_rule_results
        (run_id, rule_id, rule_version, applicability_status, eligible, evaluated,
         flagged, not_applicable, exception_count, reason, duration_seconds, details)
        VALUES (:run_id, :rule_id, :rule_version, :status, :eligible, :evaluated,
                :flagged, :not_applicable, :exception_count, :reason, :duration, CAST(:details AS jsonb))
    """), {
        "run_id": run_id, "rule_id": rule.rule_id, "rule_version": rule.version, "status": outcome.status,
        "eligible": len(outcome.evaluated), "evaluated": len(outcome.evaluated), "flagged": len(outcome.flagged),
        "not_applicable": outcome.not_applicable, "exception_count": len(outcome.findings),
        "reason": outcome.reason, "duration": outcome.duration, "details": encoded(outcome.details),
    })


def run_audit(engine, dataset_id, profile_id, selected, overrides, reports=REPORTS):
    config = configure(selected, overrides)
    started = perf_counter()
    run_id = uuid4()
    snapshot = {"schema_version": 1, "rules": {
        key: {"version": RULES[key].version, "parameters": parameters} for key, parameters in config.items()
    }}
    with engine.begin() as connection:
        dataset = get_dataset(connection, dataset_id)
        context = load_context(connection, profile_id, dataset)
        dataset_id = dataset["dataset_id"]
        for key in config:
            rule = RULES[key]
            connection.execute(text("""
                INSERT INTO audit_rules (rule_id, version, name, required_fields, optional_fields)
                VALUES (:rule_id, :version, :name, :required, :optional)
                ON CONFLICT (rule_id, version) DO NOTHING
            """), {"rule_id": key, "version": rule.version, "name": rule.name,
                   "required": list(rule.required), "optional": list(rule.optional)})
        connection.execute(text("""
            INSERT INTO audit_runs (run_id, dataset_id, calibration_profile_id, configuration_snapshot, status)
            VALUES (:run_id, :dataset_id, :profile_id, CAST(:snapshot AS jsonb), 'running')
        """), {"run_id": run_id, "dataset_id": dataset_id, "profile_id": profile_id, "snapshot": encoded(snapshot)})

    total = 0
    current_rule = None
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            rows = read_transactions(connection, dataset_id)
            total = len(rows)
            evaluated = set()
            flagged = set()
            exceptions = 0
            for key, parameters in config.items():
                current_rule = RULES[key]
                outcome = current_rule.execute(rows, parameters, context)
                insert_rule_result(connection, run_id, current_rule, outcome)
                write_findings(connection, outcome.findings, {
                    "dataset_id": dataset_id, "run_id": run_id, "rule_id": key, "rule_version": current_rule.version,
                })
                evaluated.update(outcome.evaluated)
                flagged.update(outcome.flagged)
                exceptions += len(outcome.findings)
            actual = connection.execute(text("""
                SELECT count(*), count(DISTINCT source_row_id)
                FROM audit_exceptions WHERE run_id = :run_id
            """), {"run_id": run_id}).one()
            if tuple(actual) != (exceptions, len(flagged)):
                raise RuntimeError("Audit exception counts do not reconcile.")
            finish(connection, run_id, started, "completed", total, len(evaluated), len(flagged), exceptions)
    except Exception as exc:
        # A separate transaction keeps the failed status after rolling back every finding.
        reason = f"Audit execution failed ({type(exc).__name__})."
        with engine.begin() as connection:
            if current_rule is not None:
                insert_rule_result(connection, run_id, current_rule, Outcome(status="error", reason=reason))
            finish(connection, run_id, started, "failed", total, 0, 0, 0, reason)
    return make_reports(engine, run_id, reports)


def finish(connection, run_id, started, status, total, evaluated, flagged, exceptions, error=None):
    connection.execute(text("""
        UPDATE audit_runs SET ended_at = clock_timestamp(), duration_seconds = :seconds,
            peak_memory_bytes = :memory, status = :status, total_transactions = :total,
            transactions_evaluated = :evaluated, unique_flagged = :flagged,
            total_exceptions = :exceptions, error_reason = :error
        WHERE run_id = :run_id
    """), {"run_id": run_id, "seconds": perf_counter() - started, "memory": peak_memory_bytes(),
           "status": status, "total": total, "evaluated": evaluated, "flagged": flagged,
           "exceptions": exceptions, "error": error})


def summary_for(connection, run_id):
    params = {"run_id": run_id}
    run = connection.execute(text("SELECT * FROM audit_run_summary WHERE run_id = :run_id"),
                             params).mappings().one_or_none()
    if run is None:
        raise ValueError("Audit run does not exist.")
    controls = connection.execute(text("""
        SELECT * FROM control_performance_summary WHERE run_id = :run_id ORDER BY rule_id
    """), params).mappings()
    diagnostics = connection.execute(text("""
        SELECT * FROM diagnostic_reconciliation_summary
        WHERE run_id = :run_id ORDER BY transaction_type, leg
    """), params).mappings()
    classes = connection.execute(text("""
        SELECT classification, count(*) AS n FROM audit_exceptions WHERE run_id = :run_id GROUP BY classification
    """), params)
    diagnostic_only = connection.execute(text("""
        SELECT count(*) FROM (
            SELECT source_row_id FROM audit_exceptions WHERE run_id = :run_id
            GROUP BY source_row_id HAVING bool_and(classification = 'diagnostic')
        ) flagged
    """), params).scalar_one()
    return dict(run, controls=[dict(row) for row in controls],
                diagnostics_by_leg=[dict(row) for row in diagnostics], exception_classes=dict(classes.tuples().all()),
                diagnostic_only_transactions=diagnostic_only)


def export_exceptions(connection, run_id, path):
    statement = text("""
        SELECT source_row_id, rule_id, rule_version, finding_key, transaction_type, simulation_hour,
               transaction_amount, currency, observed_value, expected_value, threshold, classification,
               explanation, evidence
        FROM transaction_exception_details WHERE run_id = :run_id
        ORDER BY rule_id, source_row_id COLLATE "C", finding_key
    """)
    with path.open("w", encoding="utf-8", newline="") as stream:
        result = connection.execution_options(yield_per=2000).execute(statement, {"run_id": run_id})
        writer = csv.writer(stream)
        writer.writerow(result.keys())
        for row in result:
            writer.writerow([encoded(value) if isinstance(value, dict) else value for value in row])


def make_reports(engine, run_id, reports):
    output = reports / str(run_id)
    output.mkdir(parents=True, exist_ok=True)
    with engine.connect() as connection:
        summary = summary_for(connection, run_id)
        export_exceptions(connection, run_id, output / "exceptions.csv")
    (output / "summary.json").write_text(encoded(summary) + "\n", encoding="utf-8")
    lines = [
        "# Audit run", "",
        f"Run {run_id} evaluated {summary['transactions_evaluated']:,} distinct transactions out of "
        f"{summary['total_transactions']:,} in dataset {summary['dataset_id']}.",
        f"Status {summary['status']}. Execution time {summary['duration_seconds']:.3f} seconds.",
        f"{summary['unique_flagged']:,} unique flagged transactions across {summary['total_exceptions']:,} findings.",
        f"{summary['diagnostic_only_transactions']:,} transactions have only diagnostic findings. "
        f"{summary['exception_classes'].get('diagnostic', 0):,} diagnostic records were recorded.",
        f"Calibration profile {summary['calibration_profile_id'] or 'none'}.", "",
        "| Control | Applicability | Eligible | Evaluated | Passed | Flagged | Not applicable | Findings | Flagged / evaluated | Reason |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["controls"]:
        ratio = f"{row['flagged_pct_of_evaluated']:.2f}%" if row["evaluated"] else "—"
        values = [row[name] for name in ("rule_id", "applicability_status", "eligible", "evaluated",
                                        "passed", "flagged", "not_applicable", "exception_count")]
        lines += ["| " + " | ".join(map(str, (*values, ratio, row["reason"] or "—"))) + " |"]
    legs = [leg for row in summary["controls"] for leg in row["details"].get("legs", [])]
    if legs:
        lines += ["", "## Balance diagnostics by leg", "",
                  "| Type | Leg | Evaluated legs | Flagged legs |",
                  "| --- | --- | ---: | ---: |"]
        for leg in legs:
            lines.append(f"| {leg['transaction_type']} | {leg['leg']} | {leg['evaluated']:,} | {leg['flagged']:,} |")
    lines += ["", "Flagged amounts and balance residuals are review or diagnostic observations.", "",
              "## Frozen run configuration", "", "```json",
              json.dumps(summary["configuration_snapshot"], indent=2), "```"]
    if summary["error_reason"]:
        lines += ["", summary["error_reason"]]
    (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("datasets")
    commands.add_parser("rules")
    calibration = commands.add_parser("calibrate")
    calibration.add_argument("--minimum-sample", type=int, default=1000)
    calibration.add_argument("--multiplier", default="2.0")
    audit = commands.add_parser("run")
    audit.add_argument("--dataset", type=UUID, help="Defaults to the original development CSV identity")
    audit.add_argument("--profile", type=UUID)
    audit.add_argument("--rules", nargs="+", choices=list(RULES), default=list(RULES))
    audit.add_argument("--config", type=Path, help="JSON rule parameter overrides")
    commands.add_parser("summary").add_argument("run_id", type=UUID)
    export = commands.add_parser("export")
    export.add_argument("run_id", type=UUID)
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "rules":
        print(json.dumps([{key: value for key, value in vars(rule).items() if key != "evaluator"}
                          for rule in RULES.values()], indent=2))
        return
    engine = None
    try:
        engine = database_engine()
        if args.command == "calibrate":
            result = create_calibration(engine, args.minimum_sample, decimal_number(args.multiplier))
            print(json.dumps(result, indent=2, default=str))
        elif args.command == "run":
            overrides = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config else {}
            result = run_audit(engine, args.dataset, args.profile, args.rules, overrides)
            print(f"{result['status']}: {result['unique_flagged']:,} flagged transactions, "
                  f"{result['total_exceptions']:,} findings, {result['duration_seconds']:.2f} seconds.")
            print(REPORTS / str(result["run_id"]) / "report.md")
            if result["status"] == "failed":
                parser.exit(1, result["error_reason"] + "\n")
        else:
            with engine.connect() as connection:
                if args.command == "datasets":
                    rows = connection.execute(text("""
                        SELECT d.dataset_id, d.source_filename, min(t.simulation_hour) AS start_hour,
                               max(t.simulation_hour) AS end_hour, count(t.source_row_id) AS rows
                        FROM datasets d LEFT JOIN clean_transactions t USING (dataset_id)
                        GROUP BY d.dataset_id ORDER BY start_hour, d.source_filename
                    """)).mappings()
                    print(json.dumps([dict(row) for row in rows], indent=2, default=str))
                elif args.command == "summary":
                    print(json.dumps(summary_for(connection, args.run_id), indent=2, default=str))
                else:
                    summary_for(connection, args.run_id)
                    export_exceptions(connection, args.run_id, args.output)
                    print(args.output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    except SQLAlchemyError:
        parser.exit(1, "PostgreSQL audit operation failed. Check migrations and database access.\n")
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
