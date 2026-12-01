# Audit exception schema

Migrations 003–005 extend the dedicated audit database.

| Relation | Purpose and key |
| --- | --- |
| audit_rules | Stable rule code and version, with names and declared fields |
| calibration_profiles | Profile UUID, calibration and development dataset IDs, lineage, method, options, creation and freeze timestamps |
| calibration_thresholds | Type-level numeric thresholds and sample counts keyed by profile and type |
| audit_runs | Immutable run ID, dataset and profile IDs, rule configuration snapshot, timestamps, counts, status, and benchmark metrics |
| audit_rule_results | Run and versioned rule key, applicability, evaluated and flagged counts, reason, duration, and JSONB leg details |
| audit_exceptions | Run, versioned rule, source transaction ID, and finding key, plus monetary values, classification, and JSONB evidence |

Audit rule results reference rule definitions. Exception rows reference their rule result and dataset-specific transaction. The finding key permits one sender and one receiver diagnosis for the same rule and transaction. It prevents inserting the same finding twice in a run. Separate runs retain their findings independently. Calibration triggers prevent edits once a profile is frozen, and the audit-run trigger preserves the snapshot and finalized run record.

The reporting views are audit_run_summary, control_performance_summary, transaction_exception_details, exception_distribution_by_type, hourly_exception_trends, and diagnostic_reconciliation_summary. They expose explicit breakdowns and counts without evaluation label fields. Count unique transactions by source ID within an audit run. Adding per-rule or per-leg counts can double-count the same transaction.

Observed, expected, and threshold amounts use PostgreSQL NUMERIC. JSONB stores rule-specific evidence such as duplicate group members, amount excess, signed residuals and contributing rolling-window IDs. Decimal values inside the evidence are encoded as strings to preserve precision for consumers. The exception classification is review or diagnostic.
