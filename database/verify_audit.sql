-- Independent verification for the default PaySim development run.
-- psql -v run_id=<run UUID> -f database/verify_audit.sql
SELECT run_id, dataset_id, calibration_profile_id, status, total_transactions,
       transactions_evaluated, unique_flagged, total_exceptions, duration_seconds, peak_memory_bytes
FROM audit_run_summary WHERE run_id = :'run_id'::uuid;

SELECT rule_id, applicability_status, eligible, evaluated, flagged, passed, not_applicable,
       exception_count, flagged_pct_of_evaluated
FROM control_performance_summary WHERE run_id = :'run_id'::uuid ORDER BY rule_id;

WITH run AS (
    SELECT * FROM audit_runs WHERE run_id = :'run_id'::uuid
), source AS (
    SELECT t.* FROM clean_transactions t JOIN run r USING (dataset_id)
), duplicate_groups AS (
    SELECT source_row_id, amount, count(*) OVER (
        PARTITION BY sender_id, receiver_id, transaction_type, simulation_hour, amount, currency
    ) AS group_size
    FROM source WHERE simulation_hour IS NOT NULL
), independent AS (
    SELECT 'R01' AS rule_id, source_row_id, 'match' AS finding_key, amount AS observed, NULL::numeric AS expected
    FROM duplicate_groups WHERE group_size > 1
    UNION ALL
    SELECT 'R02', s.source_row_id, 'amount', s.amount, NULL
    FROM source s CROSS JOIN run r JOIN calibration_thresholds c
      ON c.profile_id = r.calibration_profile_id AND c.transaction_type = s.transaction_type
    WHERE s.currency IS NULL AND s.amount > c.p99
    UNION ALL
    SELECT 'R04', s.source_row_id, 'amount', s.amount, NULL
    FROM source s CROSS JOIN run r JOIN calibration_thresholds c
      ON c.profile_id = r.calibration_profile_id AND c.transaction_type = s.transaction_type
    WHERE s.currency IS NULL AND s.amount > c.upper_fence
    UNION ALL
    SELECT 'R03', source_row_id, 'sender', sender_closing_balance,
           sender_opening_balance + CASE WHEN transaction_type = 'CASH_IN' THEN amount ELSE -amount END
    FROM source WHERE sender_id LIKE 'C%' AND transaction_type IN ('CASH_IN', 'CASH_OUT', 'DEBIT', 'PAYMENT', 'TRANSFER')
      AND abs(sender_closing_balance - sender_opening_balance -
              CASE WHEN transaction_type = 'CASH_IN' THEN amount ELSE -amount END) > .01
    UNION ALL
    SELECT 'R03', source_row_id, 'receiver', receiver_closing_balance, receiver_opening_balance + amount
    FROM source WHERE receiver_id LIKE 'C%' AND transaction_type = 'TRANSFER'
      AND abs(receiver_closing_balance - receiver_opening_balance - amount) > .01
), stored AS (
    SELECT rule_id, source_row_id, finding_key, observed_value AS observed, expected_value AS expected
    FROM audit_exceptions WHERE run_id = :'run_id'::uuid
)
SELECT (SELECT count(*) FROM independent) AS calculated_findings,
       (SELECT count(DISTINCT source_row_id) FROM independent) AS calculated_distinct_transactions,
       (SELECT count(*) FROM (SELECT * FROM independent EXCEPT ALL SELECT * FROM stored) missing) AS missing,
       (SELECT count(*) FROM (SELECT * FROM stored EXCEPT ALL SELECT * FROM independent) unexpected) AS unexpected;

SELECT transaction_type, leg, exception_records, unique_flagged, min_residual, max_residual
FROM diagnostic_reconciliation_summary
WHERE run_id = :'run_id'::uuid ORDER BY transaction_type, leg;

SELECT DISTINCT ON (rule_id) rule_id, source_row_id, transaction_type, finding_key,
       observed_value, expected_value, threshold, classification, evidence
FROM transaction_exception_details WHERE run_id = :'run_id'::uuid
ORDER BY rule_id, source_row_id, finding_key;
