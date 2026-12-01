CREATE VIEW transaction_risk_details AS
SELECT s.*, t.transaction_type, t.simulation_hour, t.amount, t.currency, t.sender_id, t.receiver_id
FROM risk_scores s
JOIN clean_transactions t USING (dataset_id, source_row_id);

CREATE VIEW risk_category_distribution AS
SELECT scoring_run_id, dataset_id, category, count(*) AS transactions
FROM transaction_risk_details GROUP BY scoring_run_id, dataset_id, category;

CREATE VIEW risk_distribution_by_transaction_type AS
SELECT scoring_run_id, dataset_id, transaction_type, category, currency,
       count(*) AS transactions, sum(amount) AS transaction_value
FROM transaction_risk_details GROUP BY scoring_run_id, dataset_id, transaction_type, category, currency;

CREATE VIEW hourly_risk_trends AS
SELECT scoring_run_id, dataset_id, simulation_hour, category, count(*) AS transactions
FROM transaction_risk_details WHERE simulation_hour IS NOT NULL
GROUP BY scoring_run_id, dataset_id, simulation_hour, category;

CREATE VIEW high_priority_investigation_queue AS
SELECT t.*, row_number() OVER (
    PARTITION BY scoring_run_id ORDER BY final_score DESC, source_row_id COLLATE "C"
) AS review_rank
FROM transaction_risk_details t WHERE category IN ('high', 'critical');

CREATE VIEW risk_contribution_summary AS
SELECT scoring_run_id, dataset_id, contribution.key AS rule_id,
       count(*) FILTER (WHERE contribution.key = ANY(triggered_review_rules)) AS triggered_transactions,
       sum(contribution.value::integer) AS raw_rule_points
FROM risk_scores CROSS JOIN LATERAL jsonb_each_text(contributions) contribution
GROUP BY scoring_run_id, dataset_id, contribution.key;

CREATE VIEW diagnostic_only_findings AS
SELECT s.scoring_run_id, s.category, s.final_score, d.*
FROM risk_scores s JOIN transaction_exception_details d USING (dataset_id, source_row_id)
WHERE d.run_id = s.audit_run_id AND d.classification = 'diagnostic'
  AND cardinality(s.triggered_review_rules) = 0;

CREATE VIEW evaluation_metric_summary AS
SELECT m.*, r.scoring_run_id, r.dataset_id, r.audit_run_id, r.prediction_fingerprint, r.evaluated_at
FROM evaluation_metrics m JOIN evaluation_runs r USING (evaluation_run_id);
