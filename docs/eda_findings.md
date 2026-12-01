# Audit IQ Phase 3 findings

The read-only PostgreSQL snapshot contains 108,717 PaySim transactions over simulation hours 1–10, totaling 19,102,540,693.86 in unspecified currency. PostgreSQL and Python agree on exact overall, type, and hourly amount totals, group counts, means and medians, and the checked type percentiles. Full working data was used for statistics. Only the four scatter panels use samples, with up to 3,500 complete pairs per panel and seed 312.

## Business findings

| Observation and evidence | Business interpretation and related control | Limitation |
| --- | --- | --- |
| 108,717 unique source IDs, zero identical feature rows beyond the first, and zero zero-value transactions. | Establishes a clean development baseline for source-identity checks and precise duplicate screening. | Different IDs or different values can still be part of a repeated payment pattern. |
| Currency is missing on all 108,717 records. Other canonical fields are populated. | Keep amount threshold calibration and reporting explicitly scoped to this dataset. | The reported totals cannot be interpreted as a specific currency or used to benchmark actual loss. |
| Mean amount 175,708.87 versus median 55,018.40, skewness 5.39, and maximum 10,000,000. | A long right tail raises the mean to 3.19 times the median. Use quantiles and IQR for initially estimating review workload. | The simulator may generate extreme observations for multiple reasons. |
| TRANSFER has 9,296 rows (8.55%) and 8.170 billion of amount (42.77%). PAYMENT has 42,528 rows (39.12%) and 466.50 million (2.44%). | A mixed-type amount cutoff would treat categories with different economics unevenly. Use type-specific high-value candidates. | Transaction values represent gross recorded amounts and do not measure financial exposure. |
| Type-specific P99 ranges from 16,207.69 for DEBIT to 3,424,393.98 for TRANSFER. It flags 1,089 rows. | P99 provides a defensible starting workload baseline for high-value review. | The thresholds are estimated in a short development window. |
| IQR 1.5, 2.0 and 3.0 exceedance counts are 2,786, 1,166 and 204. | The multiplier strongly affects the unusual-amount review queue. A 2.0 multiplier is the starting research setting. | Excess rates differ by type. Thresholds should be checked in a calibration window. |
| 42,528 merchant destination rows record zero opening and closing balances. Customer destinations have 6,793 opening zeros and 7,486 closing zeros. No negative balances were recorded. | Gate balance checks by documented availability and keep recorded customer zeros visible. | A customer zero can still reflect limited posting context or cancellation behaviour. |
| Amount Pearson correlations with origin opening and closing balance were −0.013 and −0.019. Customer destination closing correlation was 0.277. | Balance and amount measure different features. Candidate reconciliation should use posting direction and absolute residuals. | Associations can reflect transaction mix and the arithmetic of posting. Correlation does not establish causation. |
| Hour 9 had 37,628 transactions after a 78.36% jump. Hours 9–10 had 73,619 (67.72%) of the window. Hour 10 had the largest value at 7.124 billion. | Time coverage matters when estimating workloads and calibrating aggregate monitoring. | Ten simulated hours cannot establish a daily cycle, real timestamps, or calendar seasonality. |
| All 108,717 senders appear once. Among 55,434 receivers, 9,845 repeat and the highest received frequency is 78. There are no repeated sender–receiver pairs. | This window supports recipient frequency views and cannot calibrate a repeated sender-payment rule. | High receiving frequency may be attributable to ordinary account activity. |
| The top 20 receivers have 2.76% of value versus 0.57% for the top 20 senders. Top-10 shares are 1.56% and 0.34%, respectively. | Prioritization based on account concentration needs separate sender and receiver views. | These shares describe one window. They do not establish a concentration limit or suspect account. |
| Only 27 of 21,981 origin CASH_IN legs exceed 0.01, versus 8,737 of 9,296 origin TRANSFER legs. | Reconciliation workloads are unlikely to be comparable across types. Retain eligibility and residual severity as separate concepts. | Cancellation, missing ledgers, and simulator posting behaviour can produce residuals without fraud or loss. |
| Retrospective labels identify 120 rows (0.110378%). CASH_OUT has 61 positives totaling 33,551,538.38 and TRANSFER has 59 totaling 34,615,462.38. No other type has a positive label. | Keep label QA in a separate retrospective workflow. The distribution describes the simulator's marked scenarios. | Labels do not cover every financial audit exception, and this is the same development cohort. |
| Fraud-positive amounts have a mean of 568,058.34 and median of 39,077.82. Label-0 amounts have a mean of 175,275.32 and median of 55,027.94. Origin CASH_OUT legs outside tolerance occur in 4 of 61 positive and 29,459 of 33,787 label-0 rows. | A few large positives raise their mean. A reconciliation mismatch alone has weak interpretability as a fraud signal in this sample. | Mix, cancellation, and low positive counts confound comparisons. Hour 4 peaks at 1.77% on only 565 rows. |

The report tables include count, mean, median, sample standard deviation, extremes, quartiles, IQR, corrected sample skewness, and P90/P95/P99 for amounts and customer balances. Customer destination measures each use 66,189 records. The account tables rank value and frequency separately, count counterparties, and include top 10 through their rank columns within the top-20 exports.

## Larger-window benchmark and plan

A read-only scan counted source records and raw row bytes. Baseline measurements were 97.1 MB for the deep pandas transaction frame, 51.9 MB for PostgreSQL transaction and evaluation relations including indexes, and 9.75 MB for the two working CSVs. These are decimal MB. The projected columns scale by row count from those baseline measurements.

| Simulation hours | Rows | Measured raw row MB | Projected frame MB | Projected PostgreSQL MB | Projected working CSV MB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1–24 | 574,255 | 44.1 | 513.0 | 273.9 | 51.5 |
| 1–48 | 1,029,493 | 79.1 | 919.7 | 491.0 | 92.3 |
| 11–48 | 920,776 | 70.9 | 822.6 | 439.2 | 82.5 |
| 49–96 | 29,310 | 2.2 | 26.2 | 14.0 | 2.6 |

The projections are for planning. Peak process memory also includes concurrent SQL result buffers, copies, joins, and plots. PostgreSQL ingestion needs room for WAL and temporary work. Use SQL aggregates and chunked extract or controlled per-window batches for a larger Phase 4 run. Capacity was measured without exporting or loading overlapping windows.

Keep hours 1–10 as development. Calibrate with label-free hours 11–48, then freeze settings before evaluating on hours 49–96. The latter window has materially fewer rows. If per-type/group coverage is too sparse, extend forward beyond hour 96 and document the resulting contiguous holdout before inspecting labels. For rolling metrics, count only windows with a complete 24-hour lookback inside their partition. Use the raw file SHA-256 plus source row ID as lineage across exports, and assert no pair appears in multiple partitions. Quick-look windows 1–24 and 1–48 overlap development and each other, so they should remain planning comparisons.

## Reproduce the reports

Run from the AuditIQ workspace with the Phase 2 database configured:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-eda.txt
.venv\Scripts\python.exe -m src.eda
.venv\Scripts\python.exe -m jupyter nbconvert --to notebook --execute --ExecutePreprocessor.timeout=120 --output-dir=data/reports/eda/notebooks notebooks/*.ipynb
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The CLI verifies the manifest and source count, then runs named SQL blocks from database/eda_queries.sql against a repeatable read-only snapshot. Python checks group counts and financial totals, calculates statistical profiles and threshold workloads, and then joins labels for a separate retrospective analysis. The notebooks read the saved reports, display the charts, and run consistency checks. Tables, plots, executed notebooks, and summary.json are written to data/reports/eda/. The [threshold comparison](audit_threshold_research.md) and [balance applicability matrix](balance_reconciliation_limitations.md) describe the Phase 4 research inputs.
