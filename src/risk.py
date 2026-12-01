"""Replay persisted audit applicability and store immutable deterministic risk scores."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.audit import get_dataset, load_context, read_transactions
from src.audit_rules import RULES
from src.calibration_window import peak_memory_bytes
from src.database import ROOT, database_engine
from src.etl_validation import batches
from src.risk_config import (
    DEFAULT_CONFIGURATION, canonical, fingerprint, max_attainable, score_transaction, validate_configuration,
)

REPORTS = ROOT / "data/reports/risk"
DEVELOPMENT_AUDIT = UUID("90b6d465-0e3a-4c49-a5dd-465858b43e02")

INSERT_SCORE = text("""
INSERT INTO risk_scores (
    scoring_run_id, dataset_id, audit_run_id, source_row_id, raw_score,
    amount_cap_adjustment, overall_cap_adjustment, final_score, category,
    triggered_review_rules, diagnostic_rules, evaluated_rules, applicable_rules, contributions,
    configuration_version, explanation
) VALUES (
    :scoring_run_id, :dataset_id, :audit_run_id, :source_row_id, :raw_score,
    :amount_cap_adjustment, :overall_cap_adjustment, :final_score, :category,
    :triggered_review_rules, :diagnostic_rules, :evaluated_rules, :applicable_rules,
    CAST(:contributions AS jsonb), :configuration_version, :explanation
)
""")


def create_profile(engine, configuration):
    validate_configuration(configuration)
    digest = fingerprint(configuration)
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO risk_scoring_profiles
                (profile_id, configuration_version, configuration, configuration_sha256)
            VALUES (:id, :version, CAST(:configuration AS jsonb), :digest)
            ON CONFLICT (configuration_sha256) DO NOTHING
        """), {"id": uuid4(), "version": configuration["version"], "configuration": canonical(configuration),
               "digest": digest})
        return dict(connection.execute(text("""
            SELECT * FROM risk_scoring_profiles WHERE configuration_sha256 = :digest
        """), {"digest": digest}).mappings().one())


def replay(connection, audit, rows):
    """Verify each rule outcome against the saved audit and recover per-row coverage."""
    run = {"audit_run_id": audit["run_id"]}
    persisted = {
        row["rule_id"]: dict(row) for row in connection.execute(text("""
            SELECT rule_id, rule_version, applicability_status, evaluated, eligible, flagged, not_applicable, exception_count
            FROM audit_rule_results WHERE run_id = :audit_run_id
        """), run).mappings()
    }
    saved_findings = defaultdict(set)
    for row in connection.execute(text("""
        SELECT rule_id, source_row_id, finding_key, classification FROM audit_exceptions WHERE run_id = :audit_run_id
    """), run):
        saved_findings[row.rule_id].add((row.source_row_id, row.finding_key, row.classification))
    context = load_context(connection, audit["calibration_profile_id"], get_dataset(connection, audit["dataset_id"]))
    snapshot = audit["configuration_snapshot"]["rules"]
    if set(persisted) != set(snapshot):
        raise ValueError("Audit outcome coverage differs from the configuration snapshot.")
    outcomes = {}
    review_by_row = defaultdict(set)
    diagnostic_by_row = defaultdict(set)
    for key, settings in snapshot.items():
        rule = RULES.get(key)
        stored = persisted[key]
        if rule is None or rule.version != settings["version"] or rule.version != stored["rule_version"]:
            raise ValueError(f"Rule version {key} cannot be reproduced.")
        outcome = rule.execute(rows, settings["parameters"], context)
        summary = (outcome.status, len(outcome.evaluated), len(outcome.evaluated),
                   len(outcome.flagged), outcome.not_applicable, len(outcome.findings))
        if summary != tuple(stored[column] for column in (
                "applicability_status", "evaluated", "eligible", "flagged", "not_applicable", "exception_count")):
            raise ValueError(f"Rule {key} no longer reproduces its saved outcome counts.")
        keys = {(finding.source_row_id, finding.finding_key, finding.classification) for finding in outcome.findings}
        if keys != saved_findings[key]:
            raise ValueError(f"Rule {key} no longer reproduces its stored prediction keys.")
        for source_row_id, _, classification in keys:
            (diagnostic_by_row if classification == "diagnostic" else review_by_row)[source_row_id].add(key)
        outcomes[key] = outcome.evaluated
    if len(set(review_by_row) | set(diagnostic_by_row)) != audit["unique_flagged"]:
        raise ValueError("Distinct audit findings do not reconcile to the run.")
    return outcomes, review_by_row, diagnostic_by_row


def write_scores(connection, records):
    for batch in batches(records, 2000):
        connection.execute(INSERT_SCORE, batch)


def score_audit(engine, audit_run_id, profile_id):
    started = perf_counter()
    run_id = uuid4()
    with engine.begin() as connection:
        audit = connection.execute(text("""
            SELECT * FROM audit_runs WHERE run_id = :audit AND status = 'completed'
        """), {"audit": audit_run_id}).mappings().one_or_none()
        if audit is None:
            raise ValueError("A completed audit run is required.")
        dataset_id = audit["dataset_id"]
        connection.execute(text("SELECT dataset_id FROM datasets WHERE dataset_id = :id FOR UPDATE"), {"id": dataset_id})
        if connection.execute(text("SELECT 1 FROM evaluation_runs WHERE dataset_id = :id"), {"id": dataset_id}).first():
            raise ValueError("This dataset already has a frozen evaluation. Use a new unseen window for alternatives.")
        profile = connection.execute(text("SELECT * FROM risk_scoring_profiles WHERE profile_id = :id"),
                                     {"id": profile_id}).mappings().one_or_none()
        if profile is None:
            raise ValueError("Unknown scoring profile.")
        config = validate_configuration(profile["configuration"])
        if fingerprint(config) != profile["configuration_sha256"]:
            raise ValueError("Scoring profile hash mismatch.")
        rows = read_transactions(connection, dataset_id)
        if len(rows) != audit["total_transactions"]:
            raise ValueError("The audit and current transaction counts differ.")
        outcomes, reviews, diagnostics = replay(connection, audit, rows)
        maximum = max_attainable({key for key, evaluated in outcomes.items() if evaluated}, config)
        params = {"scoring_run_id": run_id, "audit_run_id": audit_run_id, "dataset_id": dataset_id}
        connection.execute(text("""
            INSERT INTO risk_scoring_runs
                (scoring_run_id, audit_run_id, dataset_id, profile_id, configuration_snapshot,
                 configuration_sha256, status, maximum_attainable_score)
            VALUES (:scoring_run_id, :audit_run_id, :dataset_id, :profile,
                    CAST(:config AS jsonb), :digest, 'running', :maximum)
        """), dict(params, profile=profile_id, config=canonical(config), digest=profile["configuration_sha256"],
                   maximum=maximum))

        def records():
            for row in rows:
                source_id = row["source_row_id"]
                evaluated = {key for key, eligible in outcomes.items() if source_id in eligible}
                result = score_transaction(reviews[source_id], diagnostics[source_id], evaluated, evaluated, config)
                result["contributions"] = canonical(result["contributions"])
                yield dict(params, source_row_id=source_id, **result)

        write_scores(connection, records())
        stats = connection.execute(text("""
            SELECT count(*) AS total,
                   count(*) FILTER (WHERE cardinality(diagnostic_rules) > 0
                       AND cardinality(triggered_review_rules) = 0 AND final_score = 0) AS diagnostic_only,
                   count(*) FILTER (WHERE cardinality(triggered_review_rules) > 0) AS review_triggers,
                   count(*) FILTER (WHERE amount_cap_adjustment > 0) AS amount_adjusted,
                   count(*) FILTER (WHERE evaluated_rules @> ARRAY['R05']) AS r05_evaluated,
                   max(final_score) AS observed_maximum
            FROM risk_scores WHERE scoring_run_id = :scoring_run_id
        """), params).mappings().one()
        expected_diagnostic = sum(1 for source_id, keys in diagnostics.items() if keys and not reviews[source_id])
        expected_review = sum(bool(keys) for keys in reviews.values())
        if stats["total"] != len(rows) or stats["diagnostic_only"] != expected_diagnostic or stats["review_triggers"] != expected_review:
            raise ValueError("Risk score counts do not reconcile to audited transactions.")
        connection.execute(text("""
            UPDATE risk_scoring_runs SET status = 'completed', ended_at = clock_timestamp(), rows = :rows,
                duration_seconds = :seconds, peak_client_bytes = :memory
            WHERE scoring_run_id = :scoring_run_id
        """), dict(params, rows=len(rows), seconds=perf_counter() - started, memory=peak_memory_bytes()))
    return risk_summary(engine, run_id)


def risk_summary(engine, run_id):
    with engine.connect() as connection:
        params = {"id": run_id}
        run = connection.execute(text("SELECT * FROM risk_scoring_runs WHERE scoring_run_id = :id"),
                                 params).mappings().one_or_none()
        if run is None:
            raise ValueError("Scoring run does not exist.")
        categories = connection.execute(text("""
            SELECT category, transactions FROM risk_category_distribution WHERE scoring_run_id = :id ORDER BY category
        """), params).all()
        scores = connection.execute(text("""
            SELECT final_score, count(*) AS transactions FROM risk_scores
            WHERE scoring_run_id = :id GROUP BY final_score ORDER BY final_score
        """), params).all()
        details = connection.execute(text("""
            SELECT count(*) FILTER (WHERE cardinality(diagnostic_rules) > 0
                       AND cardinality(triggered_review_rules) = 0 AND final_score = 0) AS diagnostic_only,
                   count(*) FILTER (WHERE cardinality(triggered_review_rules) > 0) AS review_triggers,
                   count(*) FILTER (WHERE amount_cap_adjustment > 0) AS amount_adjusted,
                   count(*) FILTER (WHERE evaluated_rules @> ARRAY['R05']) AS r05_evaluated,
                   max(final_score) AS observed_maximum
            FROM risk_scores WHERE scoring_run_id = :id
        """), params).mappings().one()
        return dict(run, categories=dict(categories), score_distribution=dict(scores), verification=dict(details))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    profile = commands.add_parser("create-profile")
    profile.add_argument("--configuration", type=Path)
    score = commands.add_parser("score")
    score.add_argument("--audit-run", required=True, type=UUID)
    score.add_argument("--profile", required=True, type=UUID)
    commands.add_parser("summary").add_argument("run_id", type=UUID)
    args = parser.parse_args()
    engine = None
    try:
        engine = database_engine()
        if args.command == "create-profile":
            config = (json.loads(args.configuration.read_text(encoding="utf-8-sig")) if args.configuration
                      else DEFAULT_CONFIGURATION)
            result = create_profile(engine, config)
        elif args.command == "score":
            result = score_audit(engine, args.audit_run, args.profile)
            REPORTS.mkdir(parents=True, exist_ok=True)
            (REPORTS / f"scoring_{result['scoring_run_id']}.json").write_text(
                json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8"
            )
        else:
            result = risk_summary(engine, args.run_id)
        print(json.dumps(result, indent=2, default=str))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    except SQLAlchemyError:
        parser.exit(1, "PostgreSQL scoring failed. Check the audit run and migrations.\n")
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
