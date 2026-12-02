# Audit IQ Power BI showcase

Three Power BI Desktop pages connect financial monitoring, internal audit controls and transaction investigation. The images below are genuine captures cropped or redacted for public viewing. They show the verified report at a point in time.

**For recruiters** · Read the page tour below or follow the [two-minute walkthrough and recording storyboard](recruiter-walkthrough.md).

**For developers** · Open the [editable PBIP project](../../dashboards/powerbi/report/AuditIQ.pbip) with the report and semantic model folders beside it. See [local setup and refresh](../../docs/powerbi_setup.md).

## Executive Financial Overview

![Executive overview with Holdout KPIs, trend charts and transaction mix](screenshots/executive.jpg)

Start with the dataset, transaction type, simulation hour and compatible run selectors. Compare transaction volume, recorded value, average amount and the transaction mix. The hour charts use simulation hours. Account rankings and transaction detail are available in the local report. The public crop ends before those visuals.

| Verified slice | Transactions | Recorded value | Weighted review triggers |
| --- | ---: | ---: | ---: |
| Development | 108,717 | 19,102,540,693.86 | 2,311 |
| Holdout | 29,310 | 4,277,631,833.22 | 647 |
| Holdout · Transfer · hour 94 | 869 | 513,096,304.00 | 41 |

![Executive overview filtered to Transfer at hour 94](screenshots/combined-filters.jpg)

The Transfer bar tooltip showed the exact amount in Desktop. Selecting a transaction cross-filters related visuals, and clearing the type and hour slicers restores the Holdout baseline.

## Risk and Internal Control Monitoring

![Risk and Control Monitoring showing risk categories, control performance and evaluation strategies](screenshots/risk-controls.jpg)

Distinguish finding records, unique flagged transactions and weighted review triggers. Multiple findings can belong to a single transaction. For Holdout, 15,135 findings corresponded to 14,201 unique flagged transactions. There were 647 weighted review triggers and 13,554 diagnostic-only transactions. Review counts and diagnostic-only counts use the selected score scope. R05 was disabled in the verified Holdout configuration. Control execution covers the whole selected audit, while supported charts respond to type and hour.

![DAX Query View results comparing frozen metrics across filter contexts and strategies](screenshots/frozen-evaluation.jpg)

The frozen high-priority strategy reviewed 452 of 29,310 transactions. It achieved **40.04% precision, 31.64% recall, 35.35% F1 and 20.52× lift**, reducing review workload by **98.46%** versus reviewing every Holdout transaction. It caught 181 of 572 simulator positives and left 391 outside the queue. The independent strategy selector changes the frozen operating point. Financial, risk and sender filters leave those frozen metrics intact.

## Transaction Investigation

![Transaction Investigation report layout with all row-level content withheld](screenshots/investigation.jpg)

Search the transaction-key or sender-account slicer via its native Search action. Use score, risk category, case status and triggered-control-set filters. Triggered controls are combinations recorded for the transaction. In the local report, inspect balances, findings, per-control contributions and any case history. High and Medium formatting was verified in orange and amber. No review trigger and No case use grey.

Right-click a transaction in the source table and choose **Drill through → Transaction Investigation**. Return via the source page tab. The verified return kept Transfer and hour 94 selected. Search is sender-only, and there is no dedicated Back button.

## Model and implementation

PostgreSQL reporting views → typed Power Query imports → fact/dimension model → DAX and report visuals.

The project has **15 PostgreSQL reporting views, 16 model tables, 21 single-direction relationships, 70 DAX measures and 66 visuals**. Facts separate transactions (one original row per dataset), audit exceptions (one finding), risk scores (one score per transaction and scope), rule executions (one result per audit and rule version), investigations and events. Dataset, run, transaction, time and type dimensions propagate filters to the applicable facts without multiplying financial amounts by the number of findings. Evaluation strategy and frozen aggregate metrics are disconnected from financial filters. Power Query assigns model data types, including fixed decimal amounts, and imports the approved PostgreSQL views. Calibration detail remains in PostgreSQL. See the [model guide](../../docs/powerbi_data_model.md) and [ten implemented DAX measures](dax-examples.md).

SQL and runtime DAX matched for Development and Holdout. Phase 7 verified data-point tooltips, conditional formatting, transaction cross-filtering, sorting, drill-through and the combined Transfer/hour filter. The [verification report](../../docs/powerbi_verification.md) records the counts, timings, and scope.

## Open and refresh locally

1. Clone the repository and follow the [local installation guide](../../README.md#run-locally-on-windows) to prepare the dedicated PostgreSQL database and the verified PaySim scope.
2. Open `dashboards/powerbi/report/AuditIQ.pbip` in Power BI Desktop. Follow the [Desktop guide](../../docs/powerbi_setup.md) for PBIP/PBIR options and PostgreSQL connection settings.
3. Refresh using the local read-only reporting role. Enter credentials in Desktop. Keep any new PBIX export local.

The existing `AuditIQ-Updated.pbix` contains imported reporting data and is kept locally. The public showcase needs no Power BI account or subscription. It presents screenshots, with no embedded interactive report. The [live Streamlit demo](https://auditiq-amannnsingh.streamlit.app/about) is a separate read-only aggregate app. PaySim values have unspecified currency. Simulated outcomes and the observed holdout performance do not establish real-world detection performance. See [PaySim attribution](../../docs/dataset_licensing.md) and [capture review](screenshot-review.md).
