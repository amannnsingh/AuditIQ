ALTER TABLE audit_rule_results ADD COLUMN details jsonb NOT NULL DEFAULT '{}'::jsonb;
CREATE OR REPLACE VIEW control_performance_summary AS
SELECT r.run_id, r.rule_id, r.rule_version, r.applicability_status, r.eligible,
       r.evaluated, r.flagged, r.not_applicable, r.exception_count, r.reason, r.duration_seconds,
       a.dataset_id, a.total_transactions, ar.name, r.evaluated - r.flagged AS passed,
       100.0 * r.flagged / nullif(r.evaluated, 0) AS flagged_pct_of_evaluated, r.details
FROM audit_rule_results r
JOIN audit_runs a USING (run_id)
JOIN audit_rules ar ON ar.rule_id = r.rule_id AND ar.version = r.rule_version;
