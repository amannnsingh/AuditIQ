"""Freeze numeric PaySim thresholds from the designated, verified calibration window."""

import json
from decimal import Decimal
from time import perf_counter
from uuid import uuid4

from sqlalchemy import text

from src.calibration_window import CALIBRATION_CSV, CALIBRATION_MANIFEST, REPORTS, WINDOWS, peak_memory_bytes
from src.etl import DEFAULT_SOURCE
from src.etl_validation import file_hash

METHOD = "Continuous numeric interpolation at position 1+(n-1)*p"
DEFAULT_OPTIONS = {"minimum_sample": 1000, "iqr_multiplier": "2.0", "currency": None}
CONFIG_VERSION = "audit-calibration-v1"

CALIBRATE = text("""
WITH ranked AS (
    SELECT transaction_type, amount,
           row_number() OVER w AS rn,
           count(*) OVER (PARTITION BY transaction_type) AS n
    FROM clean_transactions
    WHERE dataset_id = :dataset_id AND amount IS NOT NULL
    WINDOW w AS (PARTITION BY transaction_type ORDER BY amount, source_row_id)
), positions AS (
    SELECT transaction_type, n, label, 1 + (n - 1) * p AS position
    FROM (SELECT DISTINCT transaction_type, n FROM ranked) sizes
    CROSS JOIN (VALUES ('q1', .25), ('q3', .75), ('p95', .95), ('p99', .99)) percentiles(label, p)
), quantiles AS (
    SELECT r.transaction_type, max(r.n) AS sample_count, p.label,
           min(r.amount) + (max(r.amount) - min(r.amount)) * (p.position - floor(p.position)) AS value
    FROM ranked r JOIN positions p ON p.transaction_type = r.transaction_type
        AND r.rn IN (floor(p.position), ceil(p.position))
    GROUP BY r.transaction_type, p.label, p.position
)
SELECT transaction_type, max(sample_count) AS sample_count,
       max(value) FILTER (WHERE label = 'q1') AS q1,
       max(value) FILTER (WHERE label = 'q3') AS q3,
       max(value) FILTER (WHERE label = 'p95') AS p95,
       max(value) FILTER (WHERE label = 'p99') AS p99
FROM quantiles GROUP BY transaction_type ORDER BY transaction_type
""")


def create_calibration(engine, minimum_sample=1000, multiplier=Decimal("2.0")):
    started = perf_counter()
    if minimum_sample < 1:
        raise ValueError("Minimum calibration sample must be positive.")
    manifest = json.loads(CALIBRATION_MANIFEST.read_text(encoding="utf-8"))
    if file_hash(CALIBRATION_CSV) != manifest["source_sha256"]:
        raise ValueError("Calibration export differs from the feature manifest.")
    if (manifest["window"]["start"], manifest["window"]["end"]) != WINDOWS["calibration"]:
        raise ValueError("Unexpected calibration window.")
    options = dict(DEFAULT_OPTIONS, minimum_sample=minimum_sample, iqr_multiplier=str(multiplier))
    with engine.begin() as connection:
        connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        calibration = connection.execute(text("""
            SELECT dataset_id FROM datasets
            WHERE source_sha256 = :digest AND source_kind = 'paysim' AND evaluation_sha256 IS NULL
        """), {"digest": manifest["source_sha256"]}).scalar_one()
        development = connection.execute(text("""
            SELECT dataset_id FROM datasets WHERE source_sha256 = :digest AND source_kind = 'paysim'
        """), {"digest": file_hash(DEFAULT_SOURCE)}).scalar_one()
        params = {"dataset_id": calibration, "development": development}
        cal_rows, cal_start, cal_end, currencies = connection.execute(text("""
            SELECT count(*), min(simulation_hour), max(simulation_hour),
                   count(currency)
            FROM clean_transactions WHERE dataset_id = :dataset_id
        """), params).one()
        dev_rows, dev_start, dev_end = connection.execute(text("""
            SELECT count(*), min(simulation_hour), max(simulation_hour)
            FROM clean_transactions WHERE dataset_id = :development
        """), params).one()
        overlap = connection.execute(text("""
            SELECT count(*) FROM clean_transactions c
            JOIN clean_transactions d USING (source_row_id)
            WHERE c.dataset_id = :dataset_id AND d.dataset_id = :development
        """), params).scalar_one()
        if ((cal_start, cal_end) != WINDOWS["calibration"] or (dev_start, dev_end) != WINDOWS["development"]
                or cal_rows != manifest["window"]["rows"] or dev_rows != 108717 or currencies or overlap):
            raise ValueError("Calibration lineage, counts, coverage or currency checks failed.")
        thresholds = [dict(row) for row in connection.execute(CALIBRATE, params).mappings()]
        for row in thresholds:
            row["iqr"] = row["q3"] - row["q1"]
            row["upper_fence"] = (
                row["q3"] + multiplier * row["iqr"]
                if row["sample_count"] >= minimum_sample and row["iqr"] > 0 else None
            )
        profile_id = uuid4()
        profile = {
            "profile_id": profile_id, "dataset_id": calibration, "development_dataset_id": development,
            "raw_sha256": manifest["raw_sha256"], "start_hour": cal_start, "end_hour": cal_end,
            "rows": cal_rows, "method": METHOD, "configuration_version": CONFIG_VERSION,
            "options": options,
        }
        connection.execute(text("""
            INSERT INTO calibration_profiles
            (profile_id, dataset_id, development_dataset_id, raw_sha256, start_hour, end_hour,
             rows, method, configuration_version, options)
            VALUES (:profile_id, :dataset_id, :development_dataset_id, :raw_sha256, :start_hour, :end_hour,
                    :rows, :method, :configuration_version, CAST(:options AS jsonb))
        """), dict(profile, options=json.dumps(options)))
        connection.execute(text("""
            INSERT INTO calibration_thresholds
            (profile_id, transaction_type, sample_count, p95, p99, q1, q3, iqr, upper_fence)
            VALUES (:profile_id, :transaction_type, :sample_count, :p95, :p99, :q1, :q3, :iqr, :upper_fence)
        """), [dict(row, profile_id=profile_id) for row in thresholds])
        frozen_at = connection.execute(text("""
            UPDATE calibration_profiles SET frozen_at = clock_timestamp()
            WHERE profile_id = :profile_id RETURNING frozen_at
        """), profile).scalar_one()
        activity = dict(connection.execute(text("""
            WITH per_sender AS (
                SELECT sender_id, count(*) AS n FROM clean_transactions
                WHERE dataset_id = :dataset_id GROUP BY sender_id
            ), per_pair AS (
                SELECT sender_id, receiver_id, count(*) AS n,
                       count(*) FILTER (WHERE transaction_type = 'PAYMENT') AS payments
                FROM clean_transactions WHERE dataset_id = :dataset_id GROUP BY sender_id, receiver_id
            )
            SELECT (SELECT count(*) FROM per_sender) AS distinct_senders,
                   (SELECT count(*) FROM per_sender WHERE n >= 2) AS repeated_senders,
                   (SELECT max(n) FROM per_sender) AS max_sender_count,
                   count(*) FILTER (WHERE n >= 2) AS repeated_pairs,
                   count(*) FILTER (WHERE payments >= 2) AS repeated_payment_pairs,
                   count(*) FILTER (WHERE payments >= 3) AS payment_pairs_at_least_three
            FROM per_pair
        """), params).mappings().one())
        relation_bytes = connection.execute(text(
            "SELECT pg_total_relation_size('transactions') + pg_total_relation_size('evaluation_labels')"
        )).scalar_one()
    result = dict(profile, frozen_at=frozen_at, overlapping_source_ids=overlap, thresholds=thresholds,
                  activity=activity, total_transaction_and_label_relation_bytes=relation_bytes,
                  duration_seconds=perf_counter() - started, peak_process_bytes=peak_memory_bytes())
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / f"calibration_{profile_id}.json").write_text(
        json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return result
