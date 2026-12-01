# Power BI verification checkpoint

## June 2025 report binding recovery

Power BI Desktop 2.144.679.0 rejects the `definitionProperties/2.0.0` ReportDefinition schema. The generator now emits Microsoft's `definitionProperties/1.0.0/schema.json` for both the PostgreSQL project and the Desktop QA copy. The artifact remains version 4.0 and retains its local relative `datasetReference.byPath`. Validation tested the object against both Microsoft schemas after substituting each schema identifier. The payload is valid against both contracts. Power BI's reader rejects the 2.x identifier on this build.

A SHA-256 inventory comparison confirmed all existing TMDL files, page and visual JSON, PBIP manifests, and semantic model bindings were byte-identical after regeneration. The public-schema validator accepted all 75 declarative JSON artifacts in each copy. The enhancement flag is a separate Desktop setting. Enable **Store reports using enhanced metadata format (PBIR)** under File → Options and settings → Options → Preview features, then restart Desktop. An upgrade is unnecessary for this binding correction. Try the installed build with the required option enabled before considering an update.

## PostgreSQL reconciliation

| Metric | Development | Holdout |
| --- | ---: | ---: |
| Transactions | 108,717 | 29,310 |
| Recorded value | 19,102,540,693.86 | 4,277,631,833.22 |
| Average amount | 175,708.87 | 145,944.45 |
| Audit exceptions | 67,121 | 15,135 |
| Unique flagged | 57,225 | 14,201 |
| Weighted review triggers | 2,311 | 647 |
| High priority | 1,349 | 452 |
| Medium priority | 962 | 195 |
| Diagnostic only | 54,914 | 13,554 |
| Weighted review rate | 2.13% | 2.21% |

Holdout has every simulation hour from 49 to 96. Hours 93–96 account for 28,024 of 29,310 rows (95.61%). Hour 94 has 10,372 transactions. Use observed simulation hour labels and avoid treating the highly uneven counts as calendar seasonality.

Frozen strategy D returned 181 TP, 271 FP, 28,467 TN and 391 FN. Precision was 40.04%, recall 31.64%, F1 35.35%, lift 20.52×, and simulator-positive value coverage 80.28%. Ranking AP was 0.14337 and ROC-AUC was 0.65733. The stored prediction fingerprint matches the original frozen predictions.

The existing audit_iq_reporting role has SELECT on all 15 approved reporting views and no writes on them or SELECT on raw evaluation labels. Catalog checks and SQL metrics do not require knowing that role's password. Power BI refresh authentication must use the reporting account in Desktop.

The measured full-view client fetch took 1.09 s for transactions, 7.82 s for risk scores, and 4.09 s for audit exceptions. These measurements exclude Desktop import, rendering and data-cache size. See the [raw verification output](../dashboards/powerbi/verification/postgresql.json).

## Desktop runtime verification

On 1 December 2026, the operator enabled enhanced PBIR, restarted Power BI Desktop and reported a successful PostgreSQL refresh. The active project was the PostgreSQL source in `dashboards/powerbi/report`. The runtime queries below were executed in Desktop's DAX Query View against the imported model.

- The 11-column cohort query matched every Development and Holdout value in the PostgreSQL reconciliation table above. Desktop reported 1,102.3 ms.
- The frozen strategy D query returned 181 TP, 271 FP, 28,467 TN and 391 FN, with 40.04% precision, 31.64% recall, 35.35% F1, 20.52× lift and 80.28% positive value coverage. Desktop displayed AP as 0.14 and ROC-AUC as 0.66, matching PostgreSQL at that display precision. Desktop reported 239.2 ms.
- Executive Financial Overview, Risk and Internal Control Monitoring, and Transaction Investigation all rendered and were reachable via the page tabs.
- On Executive Overview, choosing Transfer reduced Holdout to 2,703 transactions and 161 weighted review triggers (5.96%). Cards, charts and the transaction table responded. Selecting one transaction reduced the transaction card to one and cross-highlighted the related charts. Clearing Transfer restored the Holdout baseline.
- Right-clicking the selected Transfer and choosing Drill through → Transaction Investigation opened the target page with one matching record and its balance and score evidence. This record had no findings or investigation history.
- The full suite passed 56 of 56 tests in 22.869 s with live PostgreSQL access. An initial restricted run skipped database fixtures and hit a Streamlit startup timeout. The full rerun passed that test.
- Desktop saved `data/reports/powerbi/AuditIQ.pbix` (35,308,880 bytes). The packaged file passed an archive integrity check and contains an imported model and three page definitions. The editable PostgreSQL PBIP remains at `dashboards/powerbi/report/AuditIQ.pbip`. Keep the PBIX local because it contains imported reporting rows.
- Actual screenshots of the three pages, Transfer slicer, cross-filtering, drill-through, and DAX results are under `data/reports/powerbi/verification`.

## Conditional formatting and filter acceptance

The editable source binds four presentation measures to four existing visuals. The Risk category chart uses Risk Chart Color. The investigation queue and score evidence use Risk Cell Color and Risk Cell Text Color. The queue and case history use Case Status Color. Existing financial and risk measures, relationships and partitions retain their original definitions. Power BI JSON schema validation passed 75 files. [Microsoft conditional formatting reference](https://learn.microsoft.com/en-us/power-bi/create-reports/desktop-conditional-table-formatting)

PostgreSQL Holdout has 452 High, 195 Medium and 28,663 No review trigger rows. All have No case. No synthetic rows or cases were created. SQL returned 869 Transfer transactions worth 513,096,304.00 and 41 review triggers at hour 94. At hour 49 the equivalent query returned 36 transactions worth 13,891,966.58 and zero triggers.

The [Desktop DAX verification query](../dashboards/powerbi/verification/desktop_filter_acceptance.dax) ran in 865.4 ms against the verified import. Workload 452, precision 40.04% and recall 31.64% remained fixed under changes to dataset, transaction type, simulation hour, sender and risk category. Strategy A changed workload to 14,201. Transfer plus hour 94 returned 869 transactions and 41 review triggers. An incompatible Development run under Holdout left the run-dependent result blank and retained the Holdout financial count. The empty-hour context returned blank finance and zero review triggers. Risk-category and sender contexts filter the score fact and leave the financial fact at the cohort total by design.

The updated editable report opened in Desktop. Its controlled refresh encountered “Attempted to read past the end of the stream.” The clean recovery and its bounded refresh timing are recorded below. The earlier PBIX remains the pre-formatting baseline. Genuine Desktop evidence is in the local `data/reports/powerbi/verification/closure` directory.

### Reproduce source checks

```powershell
.venv\Scripts\python.exe dashboards\powerbi\build_report.py
.venv\Scripts\python.exe dashboards\powerbi\build_report.py --snapshot-dir data/reports/powerbi/snapshot --output data/reports/powerbi/desktop-qa
.venv\Scripts\python.exe dashboards\powerbi\validate_pbip.py
.venv\Scripts\python.exe dashboards\powerbi\validate_pbip.py --project data/reports/powerbi/desktop-qa --output dashboards/powerbi/verification/pbir_validation_qa.json
$env:PYTHONPATH = (Get-Location).Path
.venv\Scripts\python.exe dashboards\powerbi\verify_postgresql.py
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Desktop crash diagnosis and regression

Windows Application Error event 1000 recorded Power BI Desktop 2.144.679.0 faulting in `Microsoft.Mashup.Client.UI.ni.dll` (2.144.132.0), code `0x80131623`, at 23:21:02 local time. This identifies the Desktop Power Query crash during the interrupted import. The event does not identify the underlying connector fault or explain the separate investigation queue rendering symptom. The earlier successful retry and baseline PBIX remain valid.

The full local PostgreSQL regression run passed 57 tests in 25.854 seconds, with no failures or skips. The new test checks the four formatting measures and their visual bindings.

A clean Desktop session loaded PostgreSQL data. The load dialog was still active at 44.6 seconds and the report was populated by 56.4 seconds. After applying pending queries, the banner cleared. On the corrected Investigation page, High rows showed orange score and category cells, Medium rows showed amber, and No review trigger and No case showed grey. The score evidence rendered, and the case history remained empty as expected for Holdout. Evidence files are `corrected-investigation.jpg`, `investigation-high-risk.jpg`, and `investigation-medium-risk.jpg` in the closure evidence directory.

Desktop exported `data/reports/powerbi/AuditIQ-Updated.pbix`, preserving the baseline PBIX. The new archive passed CRC validation and contains the imported DataModel, three pages, 66 visuals, and all four targeted formatting bindings. Size is 35,276,955 bytes.

The corrected PBIX was also checked interactively. Holdout hour 1 returned blank finance cards, zero review triggers and empty charts. Clearing the hour restored the baseline. Hour 94 plus Transfer returned 869 transactions, 513.10M recorded value, 41 triggers and a 4.72% review rate, matching PostgreSQL. The transaction table reordered when the amount header was toggled. Evidence includes `empty-hour-slicer.jpg`, `transfer-hour-94.jpg`, and `amount-sort.jpg`.

## Final lightweight Desktop acceptance

The remaining essential Phase 7 checks passed using the existing imported `AuditIQ-Updated.pbix`. One Desktop instance was open. Sampled free physical memory was 664 MiB at the start and 560 MiB at the end, out of 7,521 MiB. Desktop stayed open throughout. No PostgreSQL refresh, rebuild, or additional full regression run was needed.

| Check | Result | Desktop evidence |
| --- | --- | --- |
| Investigation slicers | Prior High and Medium selection evidence was retained. In the drilled scope, score 40 and the matching triggered-control set kept the row. Resolved emptied the queue and score evidence. No case restored them. Findings retain their audit scope. | `investigation-high-risk.jpg`, `investigation-medium-risk.jpg`, `investigation-slicer-combination.jpg` |
| Transaction and sender search | More options → Search accepted a transaction key prefix and a sender prefix. Selecting each result kept the expected transaction. A nonmatching sender prefix showed no results. | `sender-search.jpg` and prior drill-through evidence |
| Data-point tooltip | Transfer at hour 94 displayed 513,096,304.00, matching PostgreSQL exactly. | `transfer-data-point-tooltip.jpg` |
| Return from drill-through | Executive report tab returned to the original source page and retained Transfer and hour 94 (869 transactions and 41 triggers). The report has no dedicated Back button. | `drill-through-return.jpg` |
| Filter clearing | The native clear controls restored Holdout cards to the established 29,310-transaction baseline with recorded value 4,277,631,833.22, 647 triggers and a 2.21% review rate. The transaction and value cards display rounded figures. | `holdout-baseline-restored.jpg` |
| Frozen evaluation | Existing Desktop DAX verified isolation and strategy selection. Strategy D retained 452 reviewed, 40.04% precision, 31.64% recall, 35.35% F1 and 20.52× lift. The saved PostgreSQL fingerprint matches the project record. | `frozen-filter-isolation.jpg`, `strategy-selector-dax.jpg` and the earlier strategy D captures |

All new screenshots are in `data/reports/powerbi/verification/closure`. Temporary Desktop search and filter state was left unsaved. The prior 57-test run remains the final regression result (25.854 seconds, zero failures or skips).

The editable `dashboards/powerbi/report/AuditIQ.pbip` and `data/reports/powerbi/AuditIQ-Updated.pbix` share the intended report layout, field projections, applied filters, drill-through and formatting bindings. A comparison matched all 72 report JSON files after accounting for Desktop schema/projection serialization, empty objects, placeholder filter cards and the export's explicit enhanced-tooltip setting. The PBIX contains the imported DataModel. The model comparison relies on its export from the verified PBIP and earlier runtime reconciliation. The original `AuditIQ.pbix` and frozen evaluation evidence remain preserved.

Phase 7 is complete within the requested acceptance scope. Native page tabs provide the return path. Account search is sender-only, and the audit control slicer uses stored control sets. Phase 8 has not started.
