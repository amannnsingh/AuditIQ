# Financial audit controls

The engine uses canonical transactions and a frozen calibration profile where applicable. It records review or diagnostic findings with the values that triggered them.

## R01 · Potential duplicate transactions

Find rows with matching sender, receiver, amount, type, simulation hour, and recorded currency. The first five fields are the default matching configuration. Currency always separates groups. The source row ID identifies each member. The rule flags all group members and records a stable group identifier and the member IDs.

Example: two PAYMENTS of 100 from C1 to M2 in hour 8 form a two-row group. Both are eligible and flagged if their remaining matching fields agree. Missing configured fields make a row ineligible. Separate legitimate payments within the same hour can have identical values. The ETL handles exact ingestion duplicates separately, and the rule preserves every valid source row.

## R02 · High-value transactions

Compare the amount with the frozen P99 for its type and calibration currency. The rule requires amount and type. A fixed threshold keyed by type takes precedence. Use the same units for the threshold and the uploaded data. Unknown types, missing thresholds, currency mismatches, and undersized groups are ineligible unless a fixed override applies.

Example: an amount of 105 against a threshold of 100 yields an excess of 5, or 5%. Equality passes. A zero threshold has no percentage denominator. Evidence includes the method and selected profile ID. Large, legitimate transfers can generate findings.

## R03 · Balance reconciliation diagnostics

Use the PaySim applicability matrix. Type, amount, and the relevant customer ID and opening/closing balance pair determine eligibility. For each supported leg, calculate expected closing as opening plus the signed amount. Calculate the residual as observed closing minus expected closing and flag if its absolute value exceeds the tolerance. This rule uses exact decimal arithmetic and skips unavailable merchant destination balances and unsupported counterparty postings. It runs only for a PaySim dataset.

Example: a sender opens at 200, transfers 50, and closes at 150.02. The expected closing balance is 150 and the signed residual is +0.02, above the default 0.01 tolerance. If the receiver also differs beyond tolerance, report two leg findings with one flagged transaction. Equality with tolerance passes. Posting patterns, simulator cancellation, and incomplete information can produce residuals. [PaySim applicability and source references](balance_reconciliation_limitations.md)

## R04 · Unusual transaction amounts

Use the type-specific upper fence Q3 + multiplier × IQR. The default multiplier is 2.0. The rule requires amount and type. It accepts fixed thresholds and excludes unknown or mismatched types, missing quartiles, zero IQR, and undersized groups when an override is absent. Example: Q1 = 20 and Q3 = 50 give IQR = 30 and an upper fence of 110. An amount of 110 passes and 111 flags. The finding records the quartiles, IQR, multiplier, and actual threshold. Skewed legitimate payments and changes in transaction mix can increase the review rate.

## R05 · Repeated aggregate payments

Group configured transaction types by sender, receiver, and currency. Amount, identifiers, type, and simulation hour are required. Include individual payments at or above the configured minimum. For anchor hour h and width w, use complete hourly buckets in the inclusive range [h − w + 1, h]. Require at least the configured count and a strictly greater aggregate amount. Report only qualifying member rows in the anchor hour, with contributing IDs from the full window. All rows in an hour are treated together. The rule requires contiguous observed history and treats gaps conservatively as incomplete.

Example: hours 7–8 contain two eligible payments of 40 and 70 for one pair. At hour 8, a two-hour window with minimum count 2 and an aggregate threshold of 100 flags the anchor-hour payment and records both contributors. A group total of 100 passes. Repeated legitimate payments are possible. Both PaySim windows lack repeated sender–receiver PAYMENT pairs. R05 defaults to disabled and requires a configured aggregate threshold and adequate history for execution.
