# Risk scoring limitations

Risk scores prioritize analyst review. The initial weights express business choices and do not estimate fraud probabilities. They do not scale by control coverage. The category “not evaluated for weighted review” distinguishes a zero score without a weighted test from a zero score after weighted controls ran.

PaySim provides simulated transaction types, record identifiers, unspecified currency and hour-level steps. The active Phase 5 audit used four controls, with R05 disabled. R01 produced no findings in this holdout. With only the two amount rules awarding points here, scores took three observed values: 0, 25, and 40. The large tied groups limit numeric ranking resolution. At top 100, the deterministic source-ID sort happened to select 96 positives, but any number from 0 to 100 can be selected inside the same score-40 block. Treat that observed top-100 result as specific to the frozen tie-break and window.

Simulator-positive labels cover particular generated scenarios. Simulator label 0 does not resolve a valid audit concern. Large transaction values and balance residuals are neither confirmed losses nor evidence of regulatory compliance. Merchant balance exclusions, cancellation, incomplete ledgers and type-specific posting patterns remain relevant to reconciliation. Keep diagnosis and weighted review in separate queues.

The holdout covers one temporal slice from the same simulator and raw artifact. Calibration and holdout have disjoint raw row IDs but can share simulator mechanisms or entities. A second unseen window and operational data would be required to test transportability or evaluate changed weights. The maximum observed score does not imply maximum practical risk.
