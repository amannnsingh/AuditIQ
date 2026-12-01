-- Power BI reporting views use the migration search path, including isolated test schemas.
CREATE VIEW bi_dataset AS
WITH cohorts AS (
 SELECT dataset_id, 'Calibration' AS purpose FROM calibration_profiles
 UNION SELECT development_dataset_id, 'Development' FROM calibration_profiles
 UNION SELECT dataset_id, 'Holdout' FROM evaluation_runs
)
SELECT d.dataset_id::text AS dataset_id, c.purpose AS dataset, d.source_filename,
       (c.purpose <> 'Calibration') AS detail_available, l.valid_rows AS loaded_rows
FROM datasets d JOIN cohorts c USING (dataset_id)
JOIN etl_runs l USING (dataset_id) WHERE l.status = 'loaded';

CREATE VIEW bi_transactions AS
SELECT t.dataset_id::text AS dataset_id, t.dataset_id::text || ':' || t.source_row_id AS transaction_key,
       t.source_row_id, t.simulation_hour, t.transaction_type, t.amount,
       coalesce(t.currency, 'Unspecified') AS currency, t.sender_id, t.receiver_id,
       t.sender_opening_balance, t.sender_closing_balance, t.receiver_opening_balance, t.receiver_closing_balance
FROM clean_transactions t JOIN bi_dataset b ON b.dataset_id::uuid = t.dataset_id
WHERE b.detail_available;

CREATE VIEW bi_type AS SELECT DISTINCT transaction_type FROM bi_transactions;
CREATE VIEW bi_hour AS SELECT DISTINCT simulation_hour FROM bi_transactions WHERE simulation_hour IS NOT NULL;
CREATE VIEW bi_transaction_identity AS SELECT transaction_key FROM bi_transactions;

CREATE VIEW bi_scope AS
SELECT a.dataset_id::text AS dataset_id, a.run_id::text AS audit_run_id,
       s.scoring_run_id::text AS scoring_run_id, coalesce(s.scoring_run_id, a.run_id)::text AS scope_key,
       left(a.run_id::text, 8) || ' / ' || coalesce(left(s.scoring_run_id::text, 8), 'No scores') AS run_selection,
       a.calibration_profile_id::text AS calibration_profile_id,
       s.configuration_snapshot->>'version' AS scoring_version,
       a.started_at AT TIME ZONE 'UTC' AS audit_started_utc
FROM audit_runs a JOIN bi_dataset d ON d.dataset_id::uuid = a.dataset_id AND d.detail_available
LEFT JOIN risk_scoring_runs s ON s.dataset_id = a.dataset_id AND s.audit_run_id = a.run_id AND s.status = 'completed'
WHERE a.status = 'completed';

CREATE VIEW bi_control AS
SELECT rule_id || ':' || version AS control_key, rule_id, name AS rule_name, version FROM audit_rules;

CREATE VIEW bi_risk_category AS
SELECT * FROM (VALUES ('not_evaluated', 'Not evaluated', 0),('no_review_trigger','No review trigger',1),
 ('low','Low',2),('medium','Medium',3),('high','High',4),('critical','Critical',5))
 v(category, risk_category, category_order);

CREATE VIEW bi_investigation_status AS
SELECT * FROM (VALUES ('No case',0),('New',1),('Under review',2),('Escalated',3),('Resolved',4))
 v(investigation_status, status_order);

CREATE VIEW bi_audit_exceptions AS
SELECT e.run_id::text AS audit_run_id, t.*, e.rule_id, e.rule_id || ':' || e.rule_version AS control_key,
       e.finding_key, e.classification, e.observed_value, e.expected_value, e.threshold, e.explanation,
       CASE WHEN e.rule_id = 'R03' THEN e.evidence->>'leg' END AS balance_leg,
       CASE WHEN e.rule_id = 'R03' THEN (e.evidence->>'signed_residual')::numeric END AS signed_residual,
       left(e.evidence::text, 16000) AS structured_evidence
FROM audit_exceptions e JOIN bi_transactions t
 ON t.dataset_id::uuid = e.dataset_id AND t.source_row_id = e.source_row_id
WHERE EXISTS (SELECT 1 FROM bi_scope s WHERE s.audit_run_id::uuid = e.run_id);

CREATE VIEW bi_risk_scores AS
SELECT r.scoring_run_id::text AS scope_key, r.audit_run_id::text AS audit_run_id, t.*,
       r.final_score, r.raw_score, r.category,
       cardinality(r.triggered_review_rules) > 0 AS review_trigger,
       cardinality(r.diagnostic_rules) > 0 AND cardinality(r.triggered_review_rules) = 0 AS diagnostic_only,
       cardinality(r.triggered_review_rules) + cardinality(r.diagnostic_rules) AS triggered_count,
       nullif(array_to_string(r.triggered_review_rules || r.diagnostic_rules, ', '), '') AS triggered_controls,
       coalesce(i.status, 'No case') AS investigation_status,
       r.contributions::text AS contributions, r.amount_cap_adjustment, r.overall_cap_adjustment,
       r.explanation AS risk_explanation, r.evaluated_control_count
FROM risk_scores r JOIN bi_scope s ON s.scoring_run_id::uuid = r.scoring_run_id
JOIN bi_transactions t ON t.dataset_id::uuid = r.dataset_id AND t.source_row_id = r.source_row_id
LEFT JOIN investigations i ON i.scoring_run_id = r.scoring_run_id AND i.source_row_id = r.source_row_id;

CREATE VIEW bi_control_execution AS
SELECT c.run_id::text AS audit_run_id, c.rule_id || ':' || c.rule_version AS control_key,
       c.applicability_status AS execution_status, c.eligible, c.evaluated, c.flagged,
       c.not_applicable, c.exception_count, c.duration_seconds, c.reason
FROM audit_rule_results c WHERE EXISTS (SELECT 1 FROM bi_scope s WHERE s.audit_run_id::uuid = c.run_id);

CREATE VIEW bi_investigations AS
SELECT i.case_id::text AS case_id, i.scoring_run_id::text AS scope_key, t.transaction_key,
       i.status AS investigation_status, i.priority, i.reviewer,
       i.created_at AT TIME ZONE 'UTC' AS created_utc, i.updated_at AT TIME ZONE 'UTC' AS updated_utc,
       i.resolution,
       CASE WHEN i.status = 'Resolved' THEN extract(epoch FROM (e.resolved_at - i.created_at))::double precision / 3600 END AS resolution_hours
FROM investigations i JOIN bi_scope s ON s.scoring_run_id::uuid = i.scoring_run_id
JOIN bi_transactions t ON t.dataset_id::uuid = i.dataset_id AND t.source_row_id = i.source_row_id
LEFT JOIN LATERAL (SELECT max(created_at) AS resolved_at FROM investigation_events
                   WHERE case_id = i.case_id AND event_type = 'Case resolved') e ON true;

CREATE VIEW bi_investigation_events AS
SELECT e.event_id, i.case_id, e.event_type, e.reviewer, e.note,
       e.created_at AT TIME ZONE 'UTC' AS event_utc
FROM investigation_events e JOIN bi_investigations i ON i.case_id::uuid = e.case_id;

CREATE VIEW bi_evaluation AS
SELECT e.evaluation_run_id::text AS evaluation_run_id, e.dataset_id::text AS evaluation_dataset_id,
       e.family, e.metric_key, e.prediction_fingerprint,
       (e.metrics->>'tp')::bigint AS tp, (e.metrics->>'fp')::bigint AS fp,
       (e.metrics->>'tn')::bigint AS tn, (e.metrics->>'fn')::bigint AS fn,
       (e.metrics->>'precision')::double precision AS precision,
       (e.metrics->>'recall')::double precision AS recall,
       (e.metrics->>'f1')::double precision AS f1,
       (e.metrics->>'specificity')::double precision AS specificity,
       (e.metrics->>'false_positive_rate')::double precision AS false_positive_rate,
       (e.metrics->>'lift')::double precision AS lift,
       (e.metrics->>'review_rate')::double precision AS review_rate,
       (e.metrics->>'fraud_value_coverage')::double precision AS value_coverage,
       (e.metrics->>'average_precision')::double precision AS average_precision,
       (e.metrics->>'roc_auc')::double precision AS roc_auc
FROM evaluation_metric_summary e
WHERE e.evaluated_at IS NOT NULL AND e.family IN ('strategy','ranking');
