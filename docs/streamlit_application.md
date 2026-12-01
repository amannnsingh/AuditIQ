# Audit IQ Streamlit application

Audit IQ is a local analyst workspace over the verified PostgreSQL backend. The landing page opens the existing, scored PaySim holdout. Use the sidebar to choose Development, Holdout, Calibration, or a separate upload. Development and Holdout have precomputed results.

## Install and run

From the AuditIQ folder in PowerShell, with Python 3.12 and the dedicated PostgreSQL database configured:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-app.txt -r requirements-eda.txt
.venv\Scripts\python.exe etl.py check-db
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Reuse the existing virtual environment and database when they are already configured. Follow the [PostgreSQL setup guide](etl_pipeline.md) for a new environment. The demo relies on the saved Phase 4 audits and Phase 5 scoring and evaluation. The [holdout workflow](holdout_evaluation.md) explains how to prepare them in a fresh environment. If port 8501 is unavailable, choose an unused port with --server.port. The verified local preview used [port 64399](http://127.0.0.1:64399).

## Troubleshooting

- A PostgreSQL error indicates a connection failure or missing schema. Run etl.py check-db, then etl.py init-db using the application role.
- If charts or controls are unavailable, select a completed audit and its matching score run. The calibration dataset does not have the same precomputed results as the demo datasets.
- An upload is limited to UTF-8 CSV or the first XLSX sheet, 20 MiB and 50,000 data rows. Empty, malformed, or ambiguously mapped inputs need correction before ingestion.
- A report larger than 5,000 rows requires narrower filters. Whole-dataset CLI export remains available for historical audit runs.
- To rerun the automated suite, use `.venv\Scripts\python.exe -m unittest discover -s tests -v`. Integration fixtures create isolated schemas inside Audit IQ.

See the [user guide](user_guide.md), [architecture](frontend_architecture.md), and [security limitations](application_security_limitations.md).
