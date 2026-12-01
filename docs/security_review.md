# Phase 8A security review

The review used path-only pattern reporting, inspection of candidate source/configuration, notebook structure checks, and manual review of selected screenshots. Heuristic scans cannot guarantee the absence of secrets. Keep source eligibility separate from approval to publish.

| Affected location | Category and handling |
| --- | --- |
| `.env` | Local database configuration and credential material. Ignored. The existing connector requires credentials from the local environment. |
| `.env.example`, `setup_local_postgres.py`, `dashboards/powerbi/setup_reporting_role.py`, `src/database.py` | Example values, secure local input and credential references. The example contains a password placeholder. |
| `data/raw/`, `data/processed/` | PaySim and segregated raw simulator outcomes. Excluded from Git. |
| `data/reports/` | Quarantine details, execution logs, snapshots, predictions, investigation data and screenshots. The aggregate profile is the sole existing report exception. |
| `data/reports/powerbi/desktop-qa/`, `data/reports/powerbi/*.pbix` | QA Power Query paths and imported row-level data. The production PBIP uses local PostgreSQL parameters. Power BI's local credential store is managed outside these deliverables. |
| `**/.pbi/`, `.streamlit/secrets.toml`, IDE settings | User caches, settings and potential secrets. Excluded even when absent. |
| `docs/screenshots/` | Two manually reviewed captures of aggregate results. The Streamlit screenshot shows nonsecret experiment identifiers. Both omit per-transaction labels, account IDs and notes. |

No hardcoded working credential was confirmed in proposed source files. The working environment and its credentials were preserved. Programmatic password input and environment bindings stay in source. Full local app access is single-user and loopback. Logs, backups and screenshots of transactions or investigators stay local. [Existing application security boundaries](application_security_limitations.md)
