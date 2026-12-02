# Two-minute recruiter walkthrough

## Narration

**0:00–0:20 · Problem and architecture.** “Audit IQ helps an internal audit team decide which simulated transactions to review and trace each decision back to its evidence. PostgreSQL exposes read-only reporting views. Power Query imports them into a model that keeps transactions, findings, scores and frozen evaluation at their own grains.”

**0:20–0:50 · Executive Financial Overview.** “Holdout starts with 29,310 transactions and 4.28 billion in recorded value, in unspecified units. The type and simulation-hour filters let me isolate a specific segment. Transfer at hour 94 shows 869 transactions, and the tooltip gives the exact recorded value. I reconciled those totals to PostgreSQL.”

**0:50–1:20 · Risk and Internal Control Monitoring.** “A transaction can generate multiple findings. Diagnostic findings are separate from weighted review triggers. In Holdout there are 647 weighted triggers and 452 high-priority transactions. The high-priority strategy cuts workload by 98.46%. It reaches 40.04% precision and 31.64% recall, so many simulator positives remain outside the queue. The frozen evaluation has an independent strategy selector.”

**1:20–1:50 · Transaction Investigation.** “Drill-through carries the selected transaction into its investigation context. There I can check risk score contributions, recorded balances and control evidence. Orange and amber mark High and Medium. I return through the source page tab and keep my filter context. The public capture masks detailed rows.”

**1:50–2:00 · Close.** “The public showcase includes the editable PBIP, DAX examples and reconciliation evidence. The model illustrates audit prioritization on simulated data. The imported PBIX stays local.”

## Recording storyboard

| Time | Show | Action |
| --- | --- | --- |
| 0:00–0:20 | Showcase README | Point to the architecture and the report links. |
| 0:20–0:50 | Executive crop and combined filter crop | Call out Holdout baseline, Transfer at hour 94 and the verified tooltip amount. |
| 0:50–1:20 | Risk page and evaluation evidence | Point to 647 and 452, then explain the workload and recall trade-off. |
| 1:20–1:50 | Redacted Investigation page | Trace the workflow from source table to evidence and back. Use redacted material for a public recording. |
| 1:50–2:00 | PBIP and DAX links | End with the model, validation and simulation limitation. |

This document is a script and storyboard for a future recording.
