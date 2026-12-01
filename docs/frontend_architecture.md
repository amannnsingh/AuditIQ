# Streamlit frontend architecture

app.py registers seven native Streamlit pages. src/ui contains presentation modules and shared selectors, scope captions, cards, filters, Plotly styling, and tables. src/workspace.py owns parameterized reads against the database and ties every relevant query to a dataset, run, and scoring context. src/workspace_actions.py delegates upload, audit, and score execution to the existing engines. src/investigations.py owns case transactions. src/workspace_exports.py serializes bounded evidence files.

The sidebar scope persists during navigation within one Streamlit session. A new session opens the frozen holdout when available. SQL performs aggregation, filtering, and queue pagination. Queue pages contain 25 rows. CSV and XLSX exports use a 5,000-row limit. Streamlit caches only demo aggregate cards, keyed by scope and filters with a 45-second TTL. Successful ingestion, audit, scoring, and case updates clear that cache. Uploaded records, cases, reports, and database credentials are excluded from shared data caches.

The app connects with the existing Audit IQ application role. The Performance and Evaluation page reads only persisted aggregate evaluation metrics and frozen metadata. No page joins transaction-level evaluation labels. Investigation writes are independent of immutable scores and audit outputs. Read-only mode guards application write controls. A future deployment would require its own DB privileges and isolation model.

Local benchmarks are page and interaction measurements from Chrome. Timing depends on client startup, chart rendering, PostgreSQL state and cache warmth. The verification artifacts and screenshots are stored under data/reports/application/.

In the verified desktop session, the cold overview took 11.44 seconds, the Investigation Workspace took 2.78 seconds, the evaluation page took 0.62 seconds, and switching datasets took 0.38 seconds. Preparing and downloading the CSV took 2.92 seconds. These are timings from a single local run.

In a separate browser session with an isolated PostgreSQL schema, the two-row CSV validation and load workflow took 6.40 seconds. The one-row XLSX workflow took 4.35 seconds. Automated tests also verified noncanonical column mappings.
