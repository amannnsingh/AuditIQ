# Phase 4 audit threshold research

The comparison uses all 108,717 development records and only the transaction type and amount. Candidate values use continuous linear sample quantiles. A record exceeds a candidate when its amount is strictly greater than the unrounded value. Upper IQR fences use Q3 + multiplier × (Q3 − Q1). An exceedance estimates review workload and requires analyst context.

## Candidate comparison

Each cell shows candidate amount followed by count and percentage of the relevant type. Amounts are rounded for display. Exact candidates are in thresholds.csv.

| Type | P95 | P99 | IQR 1.5 | IQR 2.0 | IQR 3.0 |
| --- | --- | --- | --- | --- | --- |
| CASH_IN | 431,443.64 · 1,099 (5.00%) | 601,966.41 · 220 (1.00%) | 520,164.47 · 471 (2.14%) | 610,431.98 · 199 (0.91%) | 790,967.00 · 32 (0.15%) |
| CASH_OUT | 479,374.66 · 1,693 (5.00%) | 632,623.89 · 339 (1.00%) | 580,241.86 · 614 (1.81%) | 680,533.57 · 207 (0.61%) | 881,117.00 · 24 (0.07%) |
| DEBIT | 9,291.64 · 54 (5.08%) | 16,207.69 · 11 (1.03%) | 10,236.10 · 38 (3.57%) | 11,991.87 · 24 (2.26%) | 15,503.41 · 14 (1.32%) |
| PAYMENT | 29,411.31 · 2,127 (5.00%) | 41,289.82 · 426 (1.00%) | 32,659.40 · 1,367 (3.21%) | 38,395.49 · 621 (1.46%) | 49,867.66 · 120 (0.28%) |
| TRANSFER | 2,535,989.18 · 465 (5.00%) | 3,424,393.98 · 93 (1.00%) | 2,816,255.52 · 296 (3.18%) | 3,326,648.63 · 115 (1.24%) | 4,347,434.86 · 14 (0.15%) |
| All types | 5,438 (5.00%) | 1,089 (1.00%) | 2,786 (2.56%) | 1,166 (1.07%) | 204 (0.19%) |

All five types had positive IQR and at least 100 records. The research marks groups under 100 as insufficient and suppresses IQR fences for zero IQR. A percentile can still be inspected for an adequately sized zero-IQR group, with ties and the strict comparison explicitly accounted for. The 100-record gate permits development comparisons and gives only about one expected tail observation at P99. Seek at least 1,000 records per type in calibration where practical and inspect stability across time blocks before fixing a high percentile.

## Proposed starting configurations

- **High-value review.** Use type-specific P99 as the starting workload target. It captures 1,089 records in this slice. Keep the percentile and absolute thresholds configurable by type and currency. Phase 3 amounts have unspecified currency, so treat these values as PaySim development figures.
- **Unusual amount review.** Start research with a multiplier of 2.0. It captures 1,166 records compared with 2,786 at 1.5 and 204 at 3.0. DEBIT already exceeds the 2.0 fence about 2.26% of the time, so inspect DEBIT separately on calibration. The two amount rules can flag the same transaction. Deduplicate work items and retain both reasons.
- **Repeated aggregate payments.** Test at least three PAYMENT records for the same sender and receiver over a trailing, fully observed 24 simulated hours, with the aggregate amount above P99 of eligible group totals in a separate calibration window. Make the count, time horizon, and aggregate percentile configurable. Test counts of two, three, and five for workload. All three settings had zero observed groups in this 10-hour prefix, so no monetary threshold can be estimated. Keep this rule inactive pending calibration and adequate independent groups.
- **Reconciliation diagnostics.** Start with the documented applicability matrix and 0.01 as a configurable numeric tolerance for the research calculation. Inspect residual patterns by type before choosing any operational cutoff. For example, 8,737 of 9,296 origin TRANSFER legs exceed the numeric tolerance.

Thresholds were computed before any label join. The separate retrospective analysis describes this same development sample. Freeze candidate settings using the calibration window before opening labels from the later evaluation window.
