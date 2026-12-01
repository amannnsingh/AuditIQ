# Audit IQ architecture

## Phase 1

```text
Kaggle archive -> data/raw CSV -> main.py -> schema validation and DuckDB profile
                                              |-> aggregate JSON report
                                              |-> working transactions CSV
                                              |-> working evaluation labels CSV
```

`config.yaml` holds the source, target working size, and DuckDB memory budget. DuckDB reads the CSV locally, uses a 2 GB engine memory setting and a temporary spill directory, and computes the profile in SQL from Python. Output is written in batches of 10,000 rows. Raw data remains in place.

Selection starts at the earliest observed hour. Each candidate ends after a complete hour and includes every observed transaction in between. The pipeline chooses the prefix whose row count is closest to 100,000, breaking ties in favor of the earlier end. It exports rows in original source order. Empty hours can occur within the selected interval.

## Phase 2

```text
PaySim working CSV or upload -> CSV/XLSX reader -> map, validate, batch
                                                 |-> quarantine and reports
                                                 |-> PostgreSQL transactions and analytical views
PaySim evaluation CSV       -> match source row IDs -> PostgreSQL evaluation labels
```

SQLAlchemy manages database connections and transactions through Psycopg. The loader hashes source files, checks dataset identity, quarantines rejected rows, and verifies counts before committing. PostgreSQL is the application database. DuckDB remains part of source profiling and whole-hour PaySim window preparation. The preserved Phase 1 dataset spans hours 1–10. The configurable window tool supports longer contiguous evaluation periods in separate output directories.

## Phase 3

PostgreSQL supplies a repeatable read-only snapshot scoped to the PaySim development dataset. Named SQL queries calculate type, hour, and account aggregates. Python cross-checks totals and produces statistical profiles, reconciliation diagnostics, and candidate threshold workloads. Evaluation labels are joined after threshold research in a separate retrospective step. The five notebooks display the saved results and run consistency checks.

## Phase 4

The audit CLI reads canonical transactions and frozen calibration thresholds, evaluates selected versioned controls, and persists run summaries, control outcomes, and evidence in PostgreSQL. The calibration window is a separate feature-only dataset with raw record lineage. A run-level configuration snapshot records the actual settings. CSV, JSON, and Markdown reports summarize review and diagnostic findings.

## Phase 5

Migrations 006–008 add risk_scoring_profiles, risk_scoring_runs, risk_scores, evaluation_runs and evaluation_metrics. Versioned rule replay checks persisted audit outcome identities and recovers per-transaction coverage. Scoring writes the contribution and cap evidence atomically. Run and profile snapshots are immutable after completion.

The holdout workflow loads a disjoint feature-only slice, runs the frozen controls and scores, and freezes a SHA-256 fingerprint of the predictions and input amounts. Only then does a separate release process read the matching source label fields into evaluation_labels. Evaluation metrics are persisted and exported as reports. Standard transaction, audit, and score views expose no outcome-label columns.

Eight views support future reporting: transaction_risk_details, risk_category_distribution, risk_distribution_by_transaction_type, hourly_risk_trends, high_priority_investigation_queue, risk_contribution_summary, diagnostic_only_findings, and evaluation_metric_summary. The first seven provide operational analysis. The evaluation view exposes aggregate metric snapshots.

## Later phases

Later phases can add investigation status and notes linked to PostgreSQL findings and scores.

The five planned Streamlit pages cover upload and validation, financial overview, control configuration, investigation, and downloads. Power BI Desktop is planned for three pages covering financial overview, risk and control monitoring, and investigation. Streamlit and notebook tooling can be added with their corresponding phases.
