# Power BI limitations

The datasets are simulated and have unspecified currency. Total amounts are recorded gross transaction values. Findings warrant review, balance residuals are diagnostics, and risk scores are prioritization points. Simulator labels describe the PaySim evaluation exercise.

The report is local and read-only. Streamlit owns writes. The editable source uses supported schema definitions, but visual or interaction verification requires the installed Desktop build. The local QA copy may use private CSV exports of approved views and is kept under ignored data/reports. Production partitions use PostgreSQL.

The investigation selector identifies the stored triggered-control combination. A combination can contain more than one control. Sensitive case notes remain local and should be reviewed before distributing any report with data. The report imports aggregate outcome metrics and omits raw simulator labels. The source preserves all calibration data in PostgreSQL and avoids loading calibration transaction details.

Desktop verification confirmed all three pages, Transfer slicing, transaction cross-filtering and drill-through. The editable PBIP contains conditional formatting for risk and case status. Holdout contains High, Medium and No review trigger, and all 29,310 rows have No case. Low, Critical, Not evaluated, and active case statuses can be checked in the configuration. The previously refreshed local PBIX predates the formatting change.

The corrected local Desktop export is `data/reports/powerbi/AuditIQ-Updated.pbix`. The earlier `AuditIQ.pbix` remains the baseline.
