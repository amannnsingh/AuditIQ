"""PostgreSQL configuration, schema migrations and transactional ETL writes."""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "database" / "migrations"


def database_engine():
    load_dotenv(ROOT / ".env", interpolate=False)
    missing = [key for key in ("DB_NAME", "DB_USER", "DB_PASSWORD") if not os.getenv(key)]
    if missing:
        raise ValueError(f"Configure {', '.join(missing)} in .env or the environment.")
    url = URL.create(
        "postgresql+psycopg",
        username=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        host=os.getenv("DB_HOST", "localhost"), port=int(os.getenv("DB_PORT", "5432")),
        database=os.environ["DB_NAME"],
    )
    return create_engine(url, pool_pre_ping=True, hide_parameters=True,
                         connect_args={"connect_timeout": 5})


def initialize_database(engine):
    with engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(782694032)"))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
            )
        """))
        applied = set(connection.execute(text("SELECT version FROM schema_migrations")).scalars())
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            if migration.name not in applied:
                with connection.connection.driver_connection.cursor() as cursor:
                    cursor.execute(migration.read_text(encoding="utf-8-sig"), prepare=False)
                connection.execute(text("INSERT INTO schema_migrations (version) VALUES (:version)"),
                                   {"version": migration.name})


def register_run(engine, dataset, run):
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO datasets
                (dataset_id, source_sha256, source_filename, source_kind, mapping, allowed_types, evaluation_sha256)
            VALUES
                (:dataset_id, :source_sha256, :source_filename, :source_kind,
                 CAST(:mapping AS jsonb), CAST(:allowed_types AS jsonb), :evaluation_sha256)
            ON CONFLICT (source_sha256) DO NOTHING
        """), dict(dataset, mapping=json.dumps(dataset["mapping"]),
                   allowed_types=json.dumps(dataset["allowed_types"])))
        connection.execute(text("""
            INSERT INTO etl_runs (run_id, dataset_id, started_at, status)
            VALUES (:run_id, :dataset_id, :started_at, 'running')
        """), run)


def lock_dataset(connection, dataset):
    existing = connection.execute(text("""
        SELECT source_kind, mapping, allowed_types, evaluation_sha256
        FROM datasets WHERE dataset_id = :dataset_id FOR UPDATE
    """), dataset).mappings().one()
    loaded = connection.execute(text("""
        SELECT input_rows, valid_rows, rejected_rows, duplicate_rows
        FROM etl_runs WHERE dataset_id = :dataset_id AND status = 'loaded'
    """), dataset).mappings().one_or_none()
    metadata = ("source_kind", "mapping", "allowed_types", "evaluation_sha256")
    if loaded is not None:
        if any(existing[key] != dataset[key] for key in metadata):
            raise ValueError("This source hash is already loaded with different mapping or evaluation metadata.")
    else:
        connection.execute(text("""
            UPDATE datasets SET source_kind = :source_kind, mapping = CAST(:mapping AS jsonb),
                allowed_types = CAST(:allowed_types AS jsonb),
                evaluation_sha256 = :evaluation_sha256, source_filename = :source_filename
            WHERE dataset_id = :dataset_id
        """), dict(dataset, mapping=json.dumps(dataset["mapping"]),
                   allowed_types=json.dumps(dataset["allowed_types"])))
    return loaded


TRANSACTION_FIELDS = (
    "dataset_id", "run_id", "source_row_id", "simulation_hour", "transaction_type", "amount",
    "currency", "sender_id", "receiver_id", "sender_opening_balance", "sender_closing_balance",
    "receiver_opening_balance", "receiver_closing_balance",
)
ISSUE_FIELDS = (
    "dataset_id", "run_id", "issue_id", "record_number", "source_row_id", "field",
    "reason", "severity", "raw_record",
)
LABEL_FIELDS = (
    "dataset_id", "source_row_id", "is_fraud", "is_flagged_fraud",
    "transaction_source_row_id", "quarantine_issue_id",
)


def insert_batch(connection, table, fields, rows):
    if rows:
        columns = ", ".join(fields)
        values = ", ".join(f":{field}" for field in fields)
        connection.execute(text(f"INSERT INTO {table} ({columns}) VALUES ({values})"), rows)


def evaluation_summary(connection, dataset_id):
    return connection.execute(text("""
        SELECT count(*) AS evaluation_rows,
               count(*) FILTER (WHERE is_fraud) AS is_fraud_positive,
               count(*) FILTER (WHERE is_flagged_fraud) AS is_flagged_fraud_positive,
               count(*) FILTER (WHERE quarantine_issue_id IS NOT NULL) AS evaluation_quarantined_rows
        FROM evaluation_labels WHERE dataset_id = :dataset_id
    """), {"dataset_id": dataset_id}).mappings().one()


def verify_load(connection, run, issue_count, *, verify_evaluation=True):
    counts = connection.execute(text("""
        SELECT (SELECT count(*) FROM transactions WHERE dataset_id = :dataset_id) AS transactions,
               (SELECT count(*) FROM data_quality_issues WHERE dataset_id = :dataset_id) AS issues,
               (SELECT count(DISTINCT record_number) FROM data_quality_issues
                WHERE dataset_id = :dataset_id) AS quarantined
    """), run).mappings().one()
    expected = {
        "transactions": run["valid_rows"], "issues": issue_count,
        "quarantined": run["rejected_rows"] + run["duplicate_rows"],
    }
    if dict(counts) != expected or (verify_evaluation and any(
        run[key] != value for key, value in evaluation_summary(connection, run["dataset_id"]).items()
    )):
        raise RuntimeError("PostgreSQL verification counts do not reconcile.")


def finish_run(connection, run):
    connection.execute(text("""
        UPDATE etl_runs SET ended_at = :ended_at, duration_seconds = :duration_seconds,
            status = :status, input_rows = :input_rows, valid_rows = :valid_rows,
            rejected_rows = :rejected_rows, duplicate_rows = :duplicate_rows,
            inserted_rows = :inserted_rows, skipped_rows = :skipped_rows, error_code = :error_code
        WHERE run_id = :run_id
    """), run)
