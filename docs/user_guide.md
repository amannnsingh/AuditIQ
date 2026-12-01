# Audit IQ user guide

The sidebar dataset caption and run IDs define the current scope. Switching datasets chooses matching history. You can switch to a different audit or score run without mixing records from multiple runs.

| Page | What to do |
| --- | --- |
| Executive Overview | Review transactions, recorded value, and review workload. Expand Filters to choose simulation hours, transaction type, risk category, or currency. Use the top account selector to switch between senders and receivers. |
| Data Management | Inspect dataset counts, source, accepted and quarantined rows, and hour coverage. To import, select a CSV or XLSX, map the four required fields and available optional fields, validate, inspect the quarantine preview, then confirm loading. |
| Audit Configuration | Select Development or an upload, configure the controls, and use Validate configuration to check applicability. Run an audit, set weights and caps, and calculate scores. View results opens the monitoring page for the selected run. |
| Risk and Control Monitoring | Compare eligible and evaluated counts, untested coverage, flagged rows, exception records, and rule overlap. The control outcome table uses the whole run. The charts and diagnostics use the selected filters. |
| Investigation Workspace | Select a high-priority, weighted, diagnostic-only, or all-scored queue. Filter or sort the result and inspect a row's score and actual rule evidence. Save a case and use its event history to review changes. |
| Performance and Evaluation | Compare the four predefined strategies and review their confusion matrices, precision–recall and ROC curves, per-control results, and ranking capacities. This page uses the original frozen evaluation. |
| Reports and Exports | Select a report, apply relevant filters, and prepare it before downloading CSV or XLSX. Audit summaries also support HTML. Exports carry scope, filters, generation time, and limitations. |

## Two-minute demo

Open the executive overview and compare **High priority** with **Diagnostic only** on Holdout. Open Investigation Workspace, select a high-priority transaction, and expand its rule evidence. In Performance and Evaluation, compare all findings with score ≥40. The workload and simulator-positive recall change because the strategies review different populations within the same eligible dataset.

For an uploaded dataset, minimum fields are transaction type, amount, sender, and receiver. Map optional balances and simulation hour only when actually present. Uploads can use user-defined fixed amount thresholds. PaySim balance semantics and its frozen amount thresholds are scoped to PaySim. Temporal controls need eligible time information. When a dataset supplied its own calibration, a same-dataset audit is exploratory.
