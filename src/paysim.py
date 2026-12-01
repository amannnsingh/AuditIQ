"""Profile PaySim and export a reproducible whole-hour working dataset."""

import csv
import hashlib
from pathlib import Path

import duckdb

AUDIT_COLUMNS = (
    "step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig",
    "nameDest", "oldbalanceDest", "newbalanceDest",
)
LABEL_COLUMNS = ("isFraud", "isFlaggedFraud")
SOURCE_COLUMNS = AUDIT_COLUMNS + LABEL_COLUMNS
INTEGER_COLUMNS = ("step",) + LABEL_COLUMNS
NUMERIC_COLUMNS = (
    "amount", "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest",
)
DATA_TYPES = {
    column: (
        "integer" if column in INTEGER_COLUMNS else
        "decimal" if column in NUMERIC_COLUMNS else "text"
    )
    for column in SOURCE_COLUMNS
}


def validate_header(source: Path) -> list[str]:
    with source.open(encoding="utf-8-sig", newline="") as stream:
        columns = next(csv.reader(stream), [])
    if sorted(columns) != sorted(SOURCE_COLUMNS):
        raise ValueError(f"Expected PaySim header {SOURCE_COLUMNS}, found {columns}")
    return columns


def load_source(connection, source: Path) -> None:
    validate_header(source)
    connection.execute(
        """
        CREATE TEMP TABLE transactions AS
        SELECT row_number() OVER () AS source_row_id, *
        FROM read_csv(?, header = true, all_varchar = true, parallel = false)
        """,
        [str(source)],
    )
    for column in INTEGER_COLUMNS + NUMERIC_COLUMNS:
        sql_type = "BIGINT" if column in INTEGER_COLUMNS else "DECIMAL(38, 12)"
        invalid = f"TRY_CAST({column} AS {sql_type}) IS NULL"
        if column in INTEGER_COLUMNS:
            invalid += f" OR NOT regexp_full_match({column}, '[+-]?[0-9]+')"
        count = connection.execute(
            f"SELECT count(*) FROM transactions WHERE {column} IS NOT NULL AND ({invalid})"
        ).fetchone()[0]
        if count:
            raise ValueError(f"{column} contains {count} values incompatible with {sql_type}")


def distribution(connection, column: str) -> list[dict]:
    rows = connection.execute(
        f"SELECT {column}, count(*) FROM transactions GROUP BY 1 ORDER BY 1"
    ).fetchall()
    return [{"value": value, "rows": count} for value, count in rows]


def profile(connection, source: Path, columns: list[str]) -> dict:
    count_expressions = ", ".join(f"count(*) - count({c})" for c in columns)
    count, *missing = connection.execute(
        f"SELECT count(*), {count_expressions} FROM transactions"
    ).fetchone()
    distinct_rows = connection.execute(
        f"SELECT count(*) FROM (SELECT DISTINCT {', '.join(columns)} FROM transactions)"
    ).fetchone()[0]
    senders, recipients, first_step, last_step = connection.execute(
        """
        SELECT count(DISTINCT nameOrig), count(DISTINCT nameDest),
               min(step::BIGINT), max(step::BIGINT)
        FROM transactions
        """
    ).fetchone()
    amount_stats = connection.execute(
        """
        WITH amounts AS (SELECT amount::DOUBLE AS value FROM transactions)
        SELECT count(value), sum(value), min(value), max(value), avg(value),
               stddev_samp(value), quantile_cont(value, [0.25, 0.5, 0.75])
        FROM amounts
        """
    ).fetchone()
    with source.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    return {
        "original_filename": source.name,
        "source_size_bytes": source.stat().st_size,
        "source_sha256": sha256,
        "rows": count,
        "columns": len(columns),
        "source_header": columns,
        "column_data_types": DATA_TYPES,
        "missing_values": dict(zip(columns, missing, strict=True)),
        "exact_duplicate_rows_beyond_first": count - distinct_rows,
        "transaction_types": distribution(connection, "type"),
        "fraud_labels": {column: distribution(connection, column) for column in LABEL_COLUMNS},
        "amount_statistics": dict(zip(
            ("count", "sum", "min", "max", "mean", "sample_stddev", "quartiles"),
            amount_stats,
            strict=True,
        )),
        "step_range": [first_step, last_step],
        "unique_senders": senders,
        "unique_recipients": recipients,
    }


def select_window(connection, target_rows: int) -> dict:
    if target_rows < 1:
        raise ValueError("target_rows must be positive")
    missing_steps = connection.execute(
        "SELECT count(*) FROM transactions WHERE step IS NULL"
    ).fetchone()[0]
    if missing_steps:
        raise ValueError(f"Cannot select a complete time window with {missing_steps} missing steps")
    steps = connection.execute(
        "SELECT step::BIGINT, count(*) FROM transactions GROUP BY 1 ORDER BY 1"
    ).fetchall()
    if not steps:
        raise ValueError("No transactions to select")
    start = steps[0][0]
    prefixes = []
    total = 0
    for end, count in steps:
        total += count
        prefixes.append((end, total))
    end, rows = min(prefixes, key=lambda pair: abs(pair[1] - target_rows))
    return {"start_step": start, "end_step": end, "rows": rows, "target_rows": target_rows}


def export_working_dataset(connection, window: dict, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    files = (
        ("working_transactions.csv", AUDIT_COLUMNS),
        ("working_evaluation_labels.csv", LABEL_COLUMNS),
    )
    for filename, columns in files:
        fields = ("source_row_id",) + columns
        query = connection.execute(
            f"""
            SELECT {', '.join(fields)} FROM transactions
            WHERE step::BIGINT BETWEEN ? AND ? ORDER BY source_row_id
            """,
            [window["start_step"], window["end_step"]],
        )
        path = output / filename
        temporary = path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(fields)
            while batch := query.fetchmany(10_000):
                writer.writerows(batch)
        temporary.replace(path)
    return {
        **window,
        "audit_columns_including_source_row_id": len(AUDIT_COLUMNS) + 1,
        "evaluation_columns_including_source_row_id": len(LABEL_COLUMNS) + 1,
    }
