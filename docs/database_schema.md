# PostgreSQL database schema

The application role owns a dedicated database. The initialization command applies numbered migrations in order, tracks them in schema_migrations, and uses a transaction lock to serialize initialization. Append a new migration for later schema changes.

| Table | Purpose and key |
| --- | --- |
| datasets | A dataset UUID and unique SHA-256 source hash, original filename, mapping, allowed types, input kind, and optional label hash |
| etl_runs | A run UUID, dataset reference, start and end timestamps, duration, status, and reconciled row counts |
| transactions | Canonical records keyed by dataset UUID and source row ID, linked to their originating run |
| data_quality_issues | Each issue has a UUID and links to its dataset, run, physical input record number, and source row ID where available. The first issue for a record keeps the original payload as serialized JSON. |
| evaluation_labels | Simulator labels keyed by dataset and source row ID. Each row points to the matching transaction or quarantine issue using composite foreign keys. |
| schema_migrations | Migration filenames already applied |

Monetary fields use PostgreSQL NUMERIC and allow exact decimal arithmetic. Amounts must be finite and nonnegative. Balances can be negative or absent, and the database accepts mismatches. Currency is optional. Simulation hour is a positive integer. Database timestamps describe pipeline operations.

Indexes support dataset identity, simulation hour, transaction type, sender, receiver, prior runs, and quarantine lookup. The partial unique index on successful loads complements the loader's dataset row lock.

## Views

The seven standard views are clean_transactions, transaction_type_summary, hourly_transaction_summary, sender_transaction_summary, receiver_transaction_summary, etl_run_summary, and data_quality_issue_summary. Amount summaries are grouped by dataset and currency. The clean transaction view exposes explicit canonical columns. Evaluation workflows can query evaluation_labels independently. A later audit reader role can receive grants to these views without access to the label or raw quarantine tables.

## Future schema design

| Proposed table | Planned identifiers and relationships |
| --- | --- |
| audit_rules | Rule UUID with stable rule code, version, enabled flag and validated configuration |
| audit_runs | Audit run UUID with dataset reference, as-of scope, status, and snapshots of rule versions |
| audit_exceptions | Exception UUID with an audit run, rule version, dataset and eligible transaction or grouping key, plus observed and expected values |
| risk_scores | Dataset and audit-run scope plus transaction key, score, model version, and recorded contributing exceptions |
| investigations | Investigation UUID linked to an exception, with status, assigned analyst, notes and update timestamps |

See [migration 001](../database/migrations/001_initial_schema.sql) and [migration 002](../database/migrations/002_analytics_views.sql) for the exact DDL.
