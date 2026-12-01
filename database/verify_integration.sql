-- Run in the dedicated project database as audit_iq_app.
SELECT current_database() AS database_name, current_user AS application_role,
       current_setting('server_version') AS server_version,
       NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
           AS restricted_role
FROM pg_roles
WHERE rolname = current_user;

SELECT table_name, table_type
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_type, table_name;

SELECT version, applied_at FROM schema_migrations ORDER BY version;

SELECT c.relname AS table_name, con.conname AS constraint_name,
       pg_get_constraintdef(con.oid) AS definition, con.convalidated AS validated
FROM pg_constraint con
JOIN pg_class c ON c.oid = con.conrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public'
ORDER BY c.relname, con.contype, con.conname;

SELECT tablename, indexname, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;

SELECT d.dataset_id, d.source_filename, count(t.source_row_id) AS transaction_count,
       sum(t.amount) AS total_amount, round(avg(t.amount), 2) AS average_amount
FROM datasets d
LEFT JOIN clean_transactions t USING (dataset_id)
GROUP BY d.dataset_id, d.source_filename
ORDER BY d.dataset_id;

SELECT * FROM transaction_type_summary ORDER BY dataset_id, transaction_count DESC, transaction_type;
SELECT * FROM hourly_transaction_summary ORDER BY dataset_id, simulation_hour, currency;

WITH ranked AS (
    SELECT dataset_id, currency, sender_id, transaction_count, total_amount,
           row_number() OVER (
               PARTITION BY dataset_id, currency ORDER BY total_amount DESC, sender_id
           ) AS rank
    FROM sender_transaction_summary
)
SELECT * FROM ranked WHERE rank <= 10 ORDER BY dataset_id, currency, rank;

WITH ranked AS (
    SELECT dataset_id, currency, receiver_id, transaction_count, total_amount,
           row_number() OVER (
               PARTITION BY dataset_id, currency ORDER BY total_amount DESC, receiver_id
           ) AS rank
    FROM receiver_transaction_summary
)
SELECT * FROM ranked WHERE rank <= 10 ORDER BY dataset_id, currency, rank;

SELECT d.dataset_id, count(q.issue_id) AS data_quality_issues
FROM datasets d
LEFT JOIN data_quality_issues q USING (dataset_id)
GROUP BY d.dataset_id
ORDER BY d.dataset_id;

SELECT d.dataset_id, count(e.source_row_id) AS evaluation_labels,
       count(e.transaction_source_row_id) AS linked_transactions,
       count(e.quarantine_issue_id) AS linked_quarantine_rows,
       count(*) FILTER (WHERE e.is_fraud) AS fraud_positive,
       count(*) FILTER (WHERE e.is_flagged_fraud) AS flagged_positive
FROM datasets d
LEFT JOIN evaluation_labels e USING (dataset_id)
GROUP BY d.dataset_id
ORDER BY d.dataset_id;

-- Include xmin so an UPDATE with identical values still changes the fingerprint.
SELECT dataset_id, 'transactions' AS relation, count(*) AS rows,
       encode(sha256(convert_to(string_agg(
           md5(row_to_json(t)::text || t.xmin::text), '' ORDER BY source_row_id COLLATE "C"
       ), 'UTF8')), 'hex') AS fingerprint
FROM transactions t
GROUP BY dataset_id
UNION ALL
SELECT dataset_id, 'evaluation_labels', count(*),
       encode(sha256(convert_to(string_agg(
           md5(row_to_json(e)::text || e.xmin::text), '' ORDER BY source_row_id COLLATE "C"
       ), 'UTF8')), 'hex')
FROM evaluation_labels e
GROUP BY dataset_id
ORDER BY dataset_id, relation;
