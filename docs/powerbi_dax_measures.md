# DAX measure guide

DAX calculates a report value in the current filter context. A calculated column would store a value for each row at refresh. A measure recalculates when a manager changes a slicer.

The 66 measures are grouped under Financial, Scope, Audit, Risk, Investigation, and Frozen Evaluation. The complete expressions are in dashboards/powerbi/dax and in the DimDataset TMDL file.

- Financial measures count distinct source-grain transactions and accounts and summarize original amounts. Top 10 uses value, then account ID as a deterministic tie-break. Hour-over-hour change needs a populated preceding simulated hour. Cumulative value respects the selected hour range.
- Audit measures apply the chosen audit ID. Exception records count findings, while flagged transactions count unique transaction keys. Flagged value counts each flagged transaction once. Control rates use flagged divided by evaluated. A disabled rule has no evaluated denominator.
- Risk measures select a compatible score run. Review rate uses scored rows. High priority combines high and critical. Diagnostic-only means at least one diagnostic and zero weighted review triggers. A zero score expresses no awarded review points.
- Investigation measures count cases in the selected scope. Resolution time uses the last actual resolution event for a currently resolved case. Open or unrecorded resolutions have no time value.
- Evaluation measures read one frozen metric. Precision, recall, F1, specificity, false positive rate, lift, review workload, simulator-positive value coverage, AP and ROC-AUC are aggregates. They are not additive across strategies or runs. AP and ROC-AUC describe the frozen ranking independently of the selected strategy.

The Scope Status card explains missing or ambiguous audit and scoring selections. Rates with zero denominators display blank. Values have unspecified currency for PaySim.
