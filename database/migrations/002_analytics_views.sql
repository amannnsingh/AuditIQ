CREATE OR REPLACE VIEW clean_transactions AS
SELECT dataset_id, source_row_id, simulation_hour, transaction_type, amount, currency,
       sender_id, receiver_id, sender_opening_balance, sender_closing_balance,
       receiver_opening_balance, receiver_closing_balance
FROM transactions;

CREATE OR REPLACE VIEW transaction_type_summary AS
SELECT dataset_id, transaction_type, currency, count(*) AS transaction_count,
       sum(amount) AS total_amount, avg(amount) AS average_amount
FROM clean_transactions
GROUP BY dataset_id, transaction_type, currency;

CREATE OR REPLACE VIEW hourly_transaction_summary AS
SELECT dataset_id, simulation_hour, currency, count(*) AS transaction_count, sum(amount) AS total_amount
FROM clean_transactions
WHERE simulation_hour IS NOT NULL
GROUP BY dataset_id, simulation_hour, currency;

CREATE OR REPLACE VIEW sender_transaction_summary AS
SELECT dataset_id, sender_id, currency, count(*) AS transaction_count, sum(amount) AS total_amount
FROM clean_transactions
GROUP BY dataset_id, sender_id, currency;

CREATE OR REPLACE VIEW receiver_transaction_summary AS
SELECT dataset_id, receiver_id, currency, count(*) AS transaction_count, sum(amount) AS total_amount
FROM clean_transactions
GROUP BY dataset_id, receiver_id, currency;

CREATE OR REPLACE VIEW etl_run_summary AS
SELECT r.run_id, r.dataset_id, d.source_filename, d.source_kind, r.status, r.started_at,
       r.ended_at, r.duration_seconds, r.input_rows, r.valid_rows, r.rejected_rows,
       r.duplicate_rows, r.inserted_rows, r.skipped_rows, r.error_code
FROM etl_runs r
JOIN datasets d USING (dataset_id);

CREATE OR REPLACE VIEW data_quality_issue_summary AS
SELECT dataset_id, run_id, field, reason, severity, count(*) AS issue_count
FROM data_quality_issues
GROUP BY dataset_id, run_id, field, reason, severity;
