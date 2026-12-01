# Power BI report walkthrough

1. **Executive Financial Overview.** Open in the Holdout context. Compare volume and gross recorded value by simulation hour, then inspect the transaction mix and top sending and receiving accounts. Select Development for the earlier cohort. Pick a compatible audit/scoring pair to show run-dependent KPIs.
2. **Risk and Internal Control Monitoring.** Compare the risk and score distributions, R01–R05 execution status, unique flagged transactions, and diagnostic findings by type and leg. Use the dedicated frozen strategy selector for the evaluation KPI row. The separate comparison matrix lists all strategies under the unfiltered report state.
3. **Transaction Investigation.** Use a transaction key or sender alongside risk and run filters. Inspect score inputs, balances, triggered findings, and the case/event area. The transaction key is also the drill-through field from the transaction tables on the first two pages. Use the native page tabs to navigate. Clear set slicers using their native clear action. Use Streamlit to create cases and save notes.

An empty case history is expected when no case exists. The queue shows No case for those scores. Holdout metrics compare simulator labels with frozen strategies and do not change with a financial cohort selection. Use refresh after Streamlit activity to update imported cases and runs.

The updated PBIP binds score and category colors to recorded risk categories. Grey covers No review trigger and Not evaluated, blue identifies Low, amber identifies Medium, and orange and red identify High and Critical. Case colors accompany the text statuses. The local baseline PBIX predates these formatting bindings.

The corrected local Desktop export is `data/reports/powerbi/AuditIQ-Updated.pbix`. The earlier `AuditIQ.pbix` remains the baseline.

Use **More options → Search** on Transaction key or Sender account to search each dropdown. Return from a drilled transaction using the source page tab. Use each slicer's **Clear selections** control to restore its baseline.
