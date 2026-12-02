# Audit IQ public demo

A read-only Streamlit demonstration of the local Audit IQ workflow. Select Development or Holdout for financial and control views. Frozen strategy results always use the disjoint Holdout. The six pages are Executive Overview, Audit Controls, Risk Monitoring, Investigation Demo, Performance and Evaluation, and About the Project. Investigation uses fictional scenarios and fixed, session-only selections. The app reads the bundled JSON and needs only Streamlit and Plotly. It opens no database connection and implements no uploads, shared writes, transaction-level lookups or case-note access.

[Open the deployed demo](https://auditiq-amannnsingh.streamlit.app/).

## Run locally

From the repository root with Python 3.12:

```powershell
python -m pip install -r public_demo/requirements.txt
python -m streamlit run public_demo/app.py
python -m unittest discover -s public_demo/tests -v
```

## Deployment

In Community Cloud, select `amannnsingh/AuditIQ`, branch `main`, entrypoint `public_demo/app.py`, and Python 3.12 under Advanced settings. Leave Secrets empty. Community Cloud finds the dependencies and Streamlit configuration beside the entrypoint. The free service sleeps after 12 hours without traffic. A visitor can wake it. [Deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) · [Configuration precedence](https://docs.streamlit.io/deploy/streamlit-community-cloud/status) · [Limits and hibernation](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app#app-resources-and-limits)

## Reproduce the aggregates

Using the existing Audit IQ local environment and verified PostgreSQL workspace, run `python -m public_demo.export_aggregates` from the repository root. This maintenance command needs the root database dependencies. It uses migration 010's approved views and a repeatable-read, read-only transaction. Inspect the resulting JSON before publication.

- Finance groups the canonical transaction grain by transaction type and simulation hour. Sums retain the source numeric precision. Recorded values have unspecified currency.
- Risk categories and diagnostic-only versus weighted review activity use the pinned completed score run. Audit execution and finding records use the matching audit run. Findings can overlap per transaction.
- Confusion matrices, review workload, precision, recall, F1, lift, average precision and ROC AUC come from the frozen evaluation snapshots. The exporter verifies the holdout scope and stored prediction fingerprint. Full ranking curves and row-level inputs stay local.
- Totals reconcile to 108,717 Development transactions and 29,310 Holdout transactions. The separate calibration cohort is outside this demo. The JSON records scope identifiers and an export timestamp.

## Attribution and data terms

Aggregates were calculated from Edgar Lopez-Rojas's PaySim release, **Synthetic Financial Datasets For Fraud Detection**. The transformations were cohort selection, aggregation, application of Audit IQ controls and evaluation of frozen predictions against simulator outcomes. The aggregate bundle is shared under CC BY-SA 4.0. Original Audit IQ application code remains MIT licensed. No individual PaySim rows, raw labels, account IDs, predictions or investigation records are included. [Dataset and metadata](https://www.kaggle.com/ealaxi/paysim1/metadata) · [Research citation](https://www.msc-les.org/proceedings/emss/emss2016/emss2016_249.html) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) · [MIT License](../LICENSE)
