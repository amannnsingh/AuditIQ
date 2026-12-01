-- Independent verification of one completed Phase 5 evaluation.
-- psql -v evaluation_id=<uuid> -f database/verify_risk.sql
SELECT evaluation_run_id, status, rows, frozen_at, labels_loaded_at, evaluated_at,
       prediction_fingerprint, label_fingerprint
FROM evaluation_runs WHERE evaluation_run_id = :'evaluation_id'::uuid;

WITH scored_runs AS (
    SELECT scoring_run_id FROM evaluation_runs WHERE evaluation_run_id = :'evaluation_id'::uuid
    UNION
    SELECT (protocol->>'development_scoring_run_id')::uuid
    FROM evaluation_runs WHERE evaluation_run_id = :'evaluation_id'::uuid
)
SELECT s.scoring_run_id, count(*) AS scores,
       count(*) FILTER (WHERE s.raw_score <> points.sum_points
                       OR s.final_score <> s.raw_score - s.amount_cap_adjustment - s.overall_cap_adjustment)
           AS reconstruction_errors,
       count(*) FILTER (WHERE cardinality(s.diagnostic_rules) > 0
                       AND cardinality(s.triggered_review_rules) = 0 AND s.final_score <> 0)
           AS nonzero_diagnostic_only,
       count(*) FILTER (WHERE (s.contributions->>'R05')::int <> 0) AS nonzero_r05,
       count(*) FILTER (WHERE s.amount_cap_adjustment > 0) AS amount_cap_applied
FROM risk_scores s JOIN scored_runs USING (scoring_run_id)
CROSS JOIN LATERAL (
    SELECT sum(value::int) AS sum_points FROM jsonb_each_text(s.contributions)
) points
GROUP BY s.scoring_run_id ORDER BY s.scoring_run_id;

WITH joined AS (
    SELECT l.is_fraud, s.final_score, s.triggered_review_rules, s.diagnostic_rules
    FROM evaluation_runs e JOIN risk_scores s USING (scoring_run_id)
    JOIN evaluation_labels l
      ON l.dataset_id = s.dataset_id AND l.transaction_source_row_id = s.source_row_id
    WHERE e.evaluation_run_id = :'evaluation_id'::uuid
      AND s.evaluated_rules && ARRAY(SELECT jsonb_array_elements_text(e.protocol->'active_rules'))
)
SELECT strategy,
       count(*) FILTER (WHERE predicted AND is_fraud) AS tp,
       count(*) FILTER (WHERE predicted AND NOT is_fraud) AS fp,
       count(*) FILTER (WHERE NOT predicted AND NOT is_fraud) AS tn,
       count(*) FILTER (WHERE NOT predicted AND is_fraud) AS fn
FROM joined
CROSS JOIN LATERAL (VALUES
    ('A_all_findings', cardinality(triggered_review_rules) + cardinality(diagnostic_rules) > 0),
    ('B_review_only', cardinality(triggered_review_rules) > 0),
    ('C_score_ge_25', final_score >= 25),
    ('D_score_ge_40', final_score >= 40)
) decisions(strategy, predicted)
GROUP BY strategy ORDER BY strategy;

SELECT d.source_filename, d.dataset_id, count(*) AS rows,
       count(l.source_row_id) AS linked_labels,
       count(*) FILTER (WHERE l.is_fraud) AS simulator_positive
FROM datasets d
JOIN clean_transactions t USING (dataset_id)
LEFT JOIN evaluation_labels l ON l.dataset_id = t.dataset_id AND l.transaction_source_row_id = t.source_row_id
WHERE d.dataset_id = (SELECT dataset_id FROM evaluation_runs WHERE evaluation_run_id = :'evaluation_id'::uuid)
GROUP BY d.source_filename, d.dataset_id;

SELECT pg_database_size(current_database()) AS database_bytes,
       pg_total_relation_size('transactions') AS transaction_bytes,
       pg_total_relation_size('evaluation_labels') AS evaluation_label_bytes,
       pg_total_relation_size('audit_exceptions') AS audit_exception_bytes,
       pg_total_relation_size('risk_scores') AS risk_score_bytes,
       pg_total_relation_size('evaluation_metrics') AS evaluation_metric_bytes;
