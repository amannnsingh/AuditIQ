# Audit engine limitations and verification

The development dataset is synthetic PaySim activity covering 10 simulated hours. Time rows have no within-hour ordering and amounts have unspecified currency. Same-hour matches can identify possible duplicates while legitimate identical payments remain possible. Each flagged record preserves a source ID for review.

The calibration window and development window have different transaction distributions. Using the frozen profile increased R02 findings from Phase 3's development-derived 1,089 to 1,505. R04 findings increased from 1,166 to 2,155. Changes in the per-type cutoffs, especially the lower TRANSFER P99 and IQR fence, explain the different populations. The same Phase 3 reconciliation logic and 0.01 tolerance produced exactly the same six type/leg counts as the audit engine, totaling **63,461** diagnostic findings. A diagnostic is a difference from a simple posting expectation, and independent evidence is needed to determine any financial loss or fraud.

The verified run produced **67,121** exceptions on **57,225** unique transactions. Of those transactions, **54,914** had diagnostic findings only. Two balance legs can flag the same transaction and amount rules can overlap. The review workload and uniqueness measures therefore answer different questions.

R05 has no threshold and is disabled in the development run. Its rolling logic was verified with controlled fixtures. Live applicability also requires consecutive observed hourly buckets. A dataset with a gap receives no complete windows across that gap even if no transactions happened in the missing bucket. Application of the threshold on holdout data, investigation outcomes, and composite risk scoring remain future work.

A separate SQL verification recalculates the default development rules against clean_transactions and compares source IDs, rule and finding keys, and exact observed and expected values. The comparison is scoped to the verified default configuration. The stored run and forensic export preserve the applied parameters for other historical configurations.
