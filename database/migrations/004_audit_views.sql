CREATE VIEW audit_run_summary AS
SELECT a.*, d.source_filename, d.source_kind
FROM audit_runs a JOIN datasets d USING (dataset_id);

CREATE VIEW control_performance_summary AS
SELECT r.*, a.dataset_id, a.total_transactions, ar.name,
       r.evaluated - r.flagged AS passed,
       100.0 * r.flagged / nullif(r.evaluated, 0) AS flagged_pct_of_evaluated
FROM audit_rule_results r
JOIN audit_runs a USING (run_id)
JOIN audit_rules ar ON ar.rule_id = r.rule_id AND ar.version = r.rule_version;

CREATE VIEW transaction_exception_details AS
SELECT e.*, t.simulation_hour, t.transaction_type, t.amount AS transaction_amount,
       t.currency, t.sender_id, t.receiver_id
FROM audit_exceptions e
JOIN clean_transactions t USING (dataset_id, source_row_id);

CREATE VIEW exception_distribution_by_type AS
SELECT run_id, rule_id, classification, transaction_type,
       count(*) AS exception_records, count(DISTINCT source_row_id) AS unique_flagged
FROM transaction_exception_details
GROUP BY run_id, rule_id, classification, transaction_type;

CREATE VIEW hourly_exception_trends AS
SELECT run_id, simulation_hour, rule_id, classification,
       count(*) AS exception_records, count(DISTINCT source_row_id) AS unique_flagged
FROM transaction_exception_details
WHERE simulation_hour IS NOT NULL
GROUP BY run_id, simulation_hour, rule_id, classification;

CREATE VIEW diagnostic_reconciliation_summary AS
SELECT run_id, transaction_type, evidence->>'leg' AS leg,
       count(*) AS exception_records, count(DISTINCT source_row_id) AS unique_flagged,
       min((evidence->>'signed_residual')::numeric) AS min_residual,
       max((evidence->>'signed_residual')::numeric) AS max_residual,
       avg((evidence->>'absolute_residual')::numeric) AS average_absolute_residual
FROM transaction_exception_details
WHERE rule_id = 'R03' AND classification = 'diagnostic'
GROUP BY run_id, transaction_type, evidence->>'leg';
