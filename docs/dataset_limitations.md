# PaySim limitations for financial auditing

- **Simulated activity.** PaySim models mobile money. Exception rates and control results describe the simulation. Audit exceptions are leads for investigation and do not establish fraud.
- **Supporting evidence.** The CSV provides transaction attributes and account identifiers. Invoice numbers, vendor approval records, KYC information, and supporting ledger entries are unavailable.
- **Merchant balances.** The publisher documents missing destination balance information for merchant accounts. Exported zeros must be interpreted in that context.
- **Cancellation effects.** The publisher reports that transactions detected as fraud are canceled. The resulting balances can encode that outcome. Keep simulator labels in evaluation and avoid balance fields as fraud prediction features. Use balances in clearly scoped reconciliation diagnostics.
- **Reconciliation coverage.** Direction depends on transaction type. Unavailable merchant balances, cancellation, and incomplete ledger context limit the interpretation of mismatches. A diagnostic requires follow-up with supporting records.
- **Time resolution.** Each step spans one simulated hour. Within-hour elapsed time and exact event timestamps are unavailable. Source order preserves file order.
- **Currency.** The publisher describes amounts in local currency without identifying a currency code.
- **Working window.** The initial hours capture one segment of the simulation. Results can change with different hours, cycle boundaries, and transaction mixes.

[Publisher methodology and field notes](https://www.kaggle.com/ealaxi/paysim1/metadata)
