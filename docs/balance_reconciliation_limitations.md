# PaySim balance reconciliation limitations

PaySim records simulated wallet activity. Phase 3 computes directional, per-record diagnostics where the published transaction semantics and available fields support the calculation. The gap measures how the recorded closing value differs from a simple posting expectation. Posting state, timing, external cash, and incomplete counterparty balances can all affect that gap. [PaySim research paper](https://www.msc-les.org/proceedings/emss/2016/EMSS2016_249.pdf) · [Simulator transaction handlers](https://raw.githubusercontent.com/EdgarLopezPhD/PaySim/master/src/main/java/org/paysim/paysim/actors/Client.java)

## Applicability matrix

The CSV origin is the initiating account. A cash-in increases that wallet even though the account appears in the origin column.

| Type | Origin leg | Destination leg | Reason |
| --- | --- | --- | --- |
| CASH_IN | Opening + amount for a customer origin | Excluded | Cash is paid in through an agent. Published semantics establish the client credit. The public simulator implementation does not post the same amount as an opposite wallet movement on the agent leg. |
| CASH_OUT | Opening − amount for a customer origin | Excluded | A cash withdrawal decreases the client wallet. The counterparty represents a cash service endpoint and an equal wallet credit is unestablished. |
| DEBIT | Opening − amount for a customer origin | Excluded | The paper describes a transfer from mobile money to a bank account. This release lacks a documented external bank ledger posting to reconcile. |
| PAYMENT | Opening − amount for a customer origin | Excluded | The customer pays a merchant for goods or services. Merchant destination balances are unavailable in PaySim. |
| TRANSFER | Opening − amount for a customer origin | Opening + amount for a customer destination | The paper describes an internal wallet-to-wallet transfer. Both checks require a customer identifier and populated opening and closing values. |

Every checked leg requires an applicable type, a customer prefix (C), and populated amount, opening, and closing fields. For each leg, the residual is observed closing minus expected closing, using exact decimal arithmetic. The default absolute tolerance is 0.01 in unspecified currency units, configurable in config.yaml. Exact zero, nonzero within tolerance, and outside tolerance are kept as separate counts. The 0.01 setting is a research convention, with no assumed currency denomination or settlement policy.

## Observed results

| Leg | Applicable | Exact | Nonzero within 0.01 | Outside 0.01 | Median signed residual |
| --- | ---: | ---: | ---: | ---: | ---: |
| Origin CASH_IN | 21,981 | 18,122 | 3,832 | 27 | 0.00 |
| Origin CASH_OUT | 33,848 | 3,692 | 693 | 29,463 | 127,214.64 |
| Origin DEBIT | 1,064 | 797 | 50 | 217 | 0.00 |
| Origin PAYMENT | 42,528 | 21,799 | 2,992 | 17,737 | 0.00 |
| Origin TRANSFER | 9,296 | 484 | 75 | 8,737 | 570,360.75 |
| Destination TRANSFER | 9,296 | 1,656 | 360 | 7,280 | 37,712.73 |

There are 42,528 merchant destination records with both balances recorded as zero. Excluding those fields leaves customer destination zero counts of 6,793 opening and 7,486 closing. The customer zeros remain in the analysis as recorded values. A zero with a customer prefix alone cannot establish complete accounting information.

The publisher reports cancellation of transactions detected as fraud and warns against using the balance fields for fraud detection. That warning, the high residual rates even among label-0 records, and the lack of a full ledger make these results reconciliation diagnostics. Review residuals in the context of type, data availability, and posting semantics. Reserve financial-loss or fraud conclusions for corroborated investigations. [Publisher dataset metadata](https://www.kaggle.com/ealaxi/paysim1/metadata)

See balance_legs.csv for per-leg expected and observed closing balances and balance_reconciliation.csv for signed quartiles, extreme residuals, and the 95th percentile of absolute residuals. The retrospective fraud comparison is separate.
