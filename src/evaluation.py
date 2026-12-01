"""Freeze scores, release isolated holdout labels, and run the preregistered evaluation."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

import yaml
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.calibration_window import WINDOWS, peak_memory_bytes
from src.database import ROOT, database_engine
from src.etl_validation import batches, file_hash
from src.evaluation_metrics import PROTOCOL, calculate
from src.holdout import identify_holdout
from src.paysim import SOURCE_COLUMNS
from src.risk import REPORTS
from src.risk_config import canonical, fingerprint

PREDICTIONS = text("""
    SELECT s.*, t.amount, t.transaction_type, t.simulation_hour, t.currency
    FROM risk_scores s JOIN clean_transactions t USING (dataset_id, source_row_id)
    WHERE s.scoring_run_id = :id ORDER BY s.source_row_id COLLATE "C"
""").execution_options(yield_per=2000)


def hash_rows(rows, output=None):
    digest = sha256()
    count = 0
    for row in rows:
        payload = (canonical(dict(row)) + "\n").encode("ascii")
        digest.update(payload)
        if output is not None:
            output.write(payload)
        count += 1
    return digest.hexdigest(), count


def prediction_fingerprint(connection, scoring_run_id, output=None):
    rows = connection.execute(PREDICTIONS, {"id": scoring_run_id}).mappings()
    return hash_rows(rows, output)


def compare_fingerprint(actual, expected, expected_rows):
    if actual != (expected, expected_rows):
        raise ValueError("Frozen prediction fingerprint or row count mismatch.")


def freeze_predictions(engine, score_id, development_score_id, reports=REPORTS):
    evaluation_id = uuid4()
    with engine.begin() as connection:
        sql = text("""
            SELECT s.*, a.configuration_snapshot AS audit_configuration, a.calibration_profile_id
            FROM risk_scoring_runs s JOIN audit_runs a ON a.run_id = s.audit_run_id
            WHERE s.scoring_run_id = :id AND s.status = 'completed'
        """)
        score = connection.execute(sql, {"id": score_id}).mappings().one_or_none()
        development = connection.execute(sql, {"id": development_score_id}).mappings().one_or_none()
        if score is None or development is None:
            raise ValueError("Completed holdout and development scores are required.")
        profile = score["calibration_profile_id"]
        scope = identify_holdout(connection, profile)
        if (score["dataset_id"] != scope["dataset_id"] or development["dataset_id"] != scope["development_dataset_id"]
                or score["rows"] != scope["rows"]):
            raise ValueError("The scoring runs do not match the designated development and holdout datasets.")
        if (profile != development["calibration_profile_id"]
                or score["audit_configuration"] != development["audit_configuration"]
                or score["configuration_sha256"] != development["configuration_sha256"]
                or score["configuration_snapshot"] != development["configuration_snapshot"]
                or fingerprint(score["configuration_snapshot"]) != score["configuration_sha256"]
                or score["audit_configuration"]["rules"]["R05"]["parameters"]["enabled"]):
            raise ValueError("Holdout must use the same frozen development audit, calibration and scoring configuration.")
        connection.execute(text("SELECT dataset_id FROM datasets WHERE dataset_id = :id FOR UPDATE"),
                           {"id": score["dataset_id"]})
        if connection.execute(text("SELECT 1 FROM evaluation_runs WHERE dataset_id = :id"),
                              {"id": score["dataset_id"]}).first():
            raise ValueError("Predictions for this holdout dataset are already frozen.")
        if connection.execute(text("SELECT 1 FROM evaluation_labels WHERE dataset_id = :id LIMIT 1"),
                              {"id": score["dataset_id"]}).first():
            raise ValueError("The holdout already contains evaluation labels.")
        directory = reports / str(evaluation_id)
        directory.mkdir(parents=True)
        temporary = directory / "predictions.tmp"
        with temporary.open("wb") as output:
            digest, count = prediction_fingerprint(connection, score_id, output)
        if count != score["rows"]:
            raise ValueError("Prediction count differs from the completed score count.")
        active = connection.execute(text("""
            SELECT rule_id FROM audit_rule_results WHERE run_id = :id AND evaluated > 0 ORDER BY rule_id
        """), {"id": score["audit_run_id"]}).scalars().all()
        protocol = dict(PROTOCOL, active_rules=active, development_scoring_run_id=str(development_score_id),
                        first_hour=WINDOWS["holdout"][0], last_hour=WINDOWS["holdout"][1],
                        overlap=scope["overlap"])
        params = {
            "evaluation_run_id": evaluation_id, "scoring_run_id": score_id, "dataset_id": score["dataset_id"],
            "audit_run_id": score["audit_run_id"], "calibration_profile_id": profile,
            "audit_configuration_sha256": fingerprint(score["audit_configuration"]),
            "scoring_configuration_sha256": score["configuration_sha256"],
            "raw_source_sha256": scope["raw_sha256"], "prediction_fingerprint": digest,
            "protocol": canonical(protocol), "rows": count,
        }
        connection.execute(text("""
            INSERT INTO evaluation_runs (
                evaluation_run_id, scoring_run_id, dataset_id, audit_run_id, calibration_profile_id,
                audit_configuration_sha256, scoring_configuration_sha256, raw_source_sha256,
                prediction_fingerprint, protocol, rows, status
            ) VALUES (
                :evaluation_run_id, :scoring_run_id, :dataset_id, :audit_run_id, :calibration_profile_id,
                :audit_configuration_sha256, :scoring_configuration_sha256, :raw_source_sha256,
                :prediction_fingerprint, CAST(:protocol AS jsonb), :rows, 'frozen'
            )
        """), params)
        frozen = get_evaluation(connection, evaluation_id)
    temporary.replace(directory / "predictions.jsonl")
    (directory / "freeze.json").write_text(json.dumps(frozen, indent=2, default=str) + "\n", encoding="utf-8")
    return frozen


def get_evaluation(connection, evaluation_id, lock=False):
    suffix = " FOR UPDATE" if lock else ""
    row = connection.execute(text("SELECT * FROM evaluation_runs WHERE evaluation_run_id = :id" + suffix),
                             {"id": evaluation_id}).mappings().one_or_none()
    if row is None:
        raise ValueError("Predictions must be frozen before release or evaluation.")
    return dict(row)


def verify_frozen_predictions(connection, run, reports):
    prediction_file = reports / str(run["evaluation_run_id"]) / "predictions.jsonl"
    if (not prediction_file.is_file() or file_hash(prediction_file) != run["prediction_fingerprint"]):
        raise ValueError("The frozen prediction file is absent or its hash does not match.")
    compare_fingerprint(prediction_fingerprint(connection, run["scoring_run_id"]),
                        run["prediction_fingerprint"], run["rows"])


def extract_labels(source, source_ids, raw_hash):
    """Read label fields only for the frozen source IDs and verify the original file."""
    labels = {}
    digest = sha256()
    with source.open("rb") as stream:
        header = stream.readline()
        digest.update(header)
        if header.decode("utf-8-sig").rstrip("\r\n").split(",") != list(SOURCE_COLUMNS):
            raise ValueError("Unexpected PaySim header.")
        for ordinal, line in enumerate(stream, 1):
            digest.update(line)
            source_id = str(ordinal)
            if source_id not in source_ids:
                continue
            step = int(line.split(b",", 1)[0])
            if not WINDOWS["holdout"][0] <= step <= WINDOWS["holdout"][1]:
                raise ValueError("A frozen row falls outside the designated holdout window.")
            fraud, flagged = line.rstrip(b"\r\n").rsplit(b",", 2)[-2:]
            if fraud not in (b"0", b"1") or flagged not in (b"0", b"1"):
                raise ValueError("Unexpected simulator label encoding.")
            labels[source_id] = (fraud == b"1", flagged == b"1")
    if digest.hexdigest() != raw_hash or set(labels) != source_ids:
        raise ValueError("Label lineage or one-to-one coverage does not match the frozen source.")
    return labels


def label_fingerprint(connection, dataset_id):
    rows = connection.execute(text("""
        SELECT source_row_id, is_fraud, is_flagged_fraud, transaction_source_row_id
        FROM evaluation_labels WHERE dataset_id = :id ORDER BY source_row_id COLLATE "C"
    """), {"id": dataset_id}).mappings()
    return hash_rows(rows)


def release_labels(engine, evaluation_id, reports=REPORTS):
    started = perf_counter()
    with engine.begin() as connection:
        run = get_evaluation(connection, evaluation_id, lock=True)
        if run["status"] != "frozen":
            raise ValueError("Labels have already been released for this evaluation.")
        verify_frozen_predictions(connection, run, reports)
        ids = set(connection.execute(text("""
            SELECT source_row_id FROM risk_scores WHERE scoring_run_id = :id
        """), {"id": run["scoring_run_id"]}).scalars())
        if len(ids) != run["rows"]:
            raise ValueError("Frozen source ID count does not match.")
        raw = ROOT / yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))["source_csv"]
        if file_hash(raw) != run["raw_source_sha256"]:
            raise ValueError("The original CSV hash no longer matches the release manifest.")
        labels = extract_labels(raw, ids, run["raw_source_sha256"])
        records = [
            {"source_row_id": source_id, "is_fraud": labels[source_id][0], "is_flagged_fraud": labels[source_id][1],
             "transaction_source_row_id": source_id}
            for source_id in sorted(ids)
        ]
        expected_digest = hash_rows(records)
        for batch in batches(records, 2000):
            connection.execute(text("""
                INSERT INTO evaluation_labels
                    (dataset_id, source_row_id, is_fraud, is_flagged_fraud, transaction_source_row_id)
                VALUES (:dataset_id, :source_row_id, :is_fraud, :is_flagged_fraud, :transaction_source_row_id)
            """), [dict(row, dataset_id=run["dataset_id"]) for row in batch])
        if label_fingerprint(connection, run["dataset_id"]) != expected_digest:
            raise ValueError("Loaded labels differ from the one-to-one source records.")
        verify_frozen_predictions(connection, run, reports)
        connection.execute(text("""
            UPDATE evaluation_runs SET status = 'labels_loaded', labels_loaded_at = clock_timestamp(),
                label_fingerprint = :digest, label_load_seconds = :seconds, label_peak_client_bytes = :memory
            WHERE evaluation_run_id = :id
        """), {"id": evaluation_id, "digest": expected_digest[0],
               "seconds": perf_counter() - started, "memory": peak_memory_bytes()})
        released = get_evaluation(connection, evaluation_id)
    return released


def evaluation_inputs(connection, run):
    rows = connection.execute(text("""
        SELECT s.source_row_id, t.amount, t.transaction_type, t.simulation_hour,
               s.category, s.final_score, s.triggered_review_rules, s.diagnostic_rules,
               s.evaluated_rules, l.is_fraud, l.is_flagged_fraud
        FROM risk_scores s
        JOIN clean_transactions t USING (dataset_id, source_row_id)
        JOIN evaluation_labels l ON l.dataset_id = s.dataset_id AND l.transaction_source_row_id = s.source_row_id
        WHERE s.scoring_run_id = :id ORDER BY s.source_row_id COLLATE "C"
    """), {"id": run["scoring_run_id"]}).mappings().all()
    if len(rows) != run["rows"]:
        raise ValueError("Evaluation labels no longer link one-to-one.")
    return rows


def evaluate(engine, evaluation_id, reports=REPORTS):
    started = perf_counter()
    with engine.begin() as connection:
        run = get_evaluation(connection, evaluation_id, lock=True)
        if run["status"] != "labels_loaded":
            raise ValueError("Run evaluation once after the verified label release. Use export to regenerate reports.")
        verify_frozen_predictions(connection, run, reports)
        if label_fingerprint(connection, run["dataset_id"]) != (run["label_fingerprint"], run["rows"]):
            raise ValueError("The released evaluation labels have changed.")
        rows = evaluation_inputs(connection, run)
        metrics = calculate(rows, set(run["protocol"]["active_rules"]))
        metrics["population", "holdout"]["flagged_positive"] = sum(row["is_flagged_fraud"] for row in rows)
        records = [
            {"id": evaluation_id, "family": family, "key": key, "metrics": canonical(values)}
            for (family, key), values in sorted(metrics.items())
        ]
        connection.execute(text("""
            INSERT INTO evaluation_metrics (evaluation_run_id, family, metric_key, metrics)
            VALUES (:id, :family, :key, CAST(:metrics AS jsonb))
        """), records)
        connection.execute(text("""
            UPDATE evaluation_runs SET status = 'evaluated', evaluated_at = clock_timestamp(),
                evaluation_seconds = :seconds, evaluation_peak_client_bytes = :memory
            WHERE evaluation_run_id = :id
        """), {"id": evaluation_id, "seconds": perf_counter() - started, "memory": peak_memory_bytes()})
        result = get_evaluation(connection, evaluation_id)
    return result


def export(engine, evaluation_id, reports=REPORTS):
    from src.evaluation_reporting import write_report

    with engine.connect() as connection:
        run = get_evaluation(connection, evaluation_id)
        if run["status"] != "evaluated":
            raise ValueError("Complete the evaluation before exporting reports.")
        verify_frozen_predictions(connection, run, reports)
        records = connection.execute(text("""
            SELECT family, metric_key, metrics FROM evaluation_metric_summary
            WHERE evaluation_run_id = :id ORDER BY family, metric_key
        """), {"id": evaluation_id}).all()
    return write_report(run, {(row.family, row.metric_key): row.metrics for row in records}, reports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("--score", required=True, type=UUID)
    freeze.add_argument("--development-score", required=True, type=UUID)
    for command in ("release-labels", "evaluate", "export"):
        commands.add_parser(command).add_argument("evaluation_id", type=UUID)
    args = parser.parse_args()
    engine = None
    try:
        engine = database_engine()
        if args.command == "freeze":
            result = freeze_predictions(engine, args.score, args.development_score)
        elif args.command == "release-labels":
            result = release_labels(engine, args.evaluation_id)
        elif args.command == "evaluate":
            result = evaluate(engine, args.evaluation_id)
        else:
            result = {"report": str(export(engine, args.evaluation_id))}
        print(json.dumps(result, indent=2, default=str))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    except SQLAlchemyError:
        parser.exit(1, "PostgreSQL evaluation failed. Check the frozen evaluation and database access.\n")
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
