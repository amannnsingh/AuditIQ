# Explainable risk scoring methodology

Audit IQ assigns integer review points to versioned audit findings. The first immutable profile is risk-v1, stored under profile UUID 82236092-57fe-48a9-901d-26d65cf35459 with configuration SHA-256 cc35d3dc9d3de6d345d884d4a02f2c96fcbc179b9b59b712375ba6f9803280bd.

| Rule | Points per evaluated transaction with a review finding |
| --- | ---: |
| R01 Potential duplicates | 30 |
| R02 High value | 25 |
| R03 Balance diagnostics | 0 |
| R04 Unusual amount | 25 |
| R05 Repeated aggregate payments | 30 |

For each rule, award its weight once if it was evaluated and generated a review finding. Diagnostic, disabled, and unevaluated controls contribute zero. The raw score is the sum of the rule contributions. Subtract max(0, R02 + R04 − 40), then cap the result at 100. No adjustment is made for the number of active controls.

A transaction flagged by both amount rules gets 50 raw points and 40 final points. It retains both rule contributions and a 10-point cap adjustment. One or two R03 balance legs add zero points and remain visible as diagnostic evidence.

| Final score | Category |
| --- | --- |
| 0, with at least one positive-weight control evaluated | No review trigger |
| 0, with no positive-weight control evaluated | Not evaluated for weighted review |
| 1–24 | Low |
| 25–39 | Medium |
| 40–69 | High |
| 70–100 | Critical |

Zero means the engine awarded no review points under this configuration. Coverage and transaction safety are separate questions. The maximum attainable score is 70 with R05 disabled and the remaining weighted controls available. Both observed maxima were 40 because R01 produced no findings. The active configuration and score distribution are reported separately.

Scoring reads clean transactions and verifies Phase 4 rule coverage by replaying the saved rule versions and parameters. It refuses to score if evaluated counts or saved finding identities no longer match. The score run persists immutable per-row review and diagnostic rule lists, applicable and evaluated controls, contributions, both cap adjustments, version, and a human-readable explanation. Applicable and evaluated sets coincide for these completed Phase 4 controls.

Profiles can set integer weights from 0 to 100, a configurable amount group cap and overall cap from 1 to 100, and strictly increasing positive category boundaries ending at 100. R03 remains diagnostic-only and must have weight zero. Supply the complete JSON object to create-profile --configuration and give alternatives a distinct version. An already frozen holdout cannot be rescored with alternatives.

## Reconciled development results

| Category | Transactions |
| --- | ---: |
| No review trigger | 106,406 |
| Medium | 962 |
| High | 1,349 |
| Not evaluated, Low, Critical | 0 each |

All 108,717 transactions received a score. The 54,914 diagnostic-only transactions received zero points. The other 2,311 of the 57,225 Phase 4 flagged transactions had review triggers, including 1,349 whose combined amount points were capped. R05 contributed zero. The [reproduction guide](holdout_evaluation.md) provides the exact commands.
