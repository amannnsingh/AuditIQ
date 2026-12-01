# ETL data quality rules

| Check | Handling |
| --- | --- |
| Missing or ambiguous headers | Fail the run. Supply a unique source header for each mapped field. |
| Missing amount, type, sender, receiver or mapped source ID | Quarantine the record with field-level reasons. Whitespace-only identifiers count as empty. |
| Amount and balances | Reject malformed or non-finite numbers and values exceeding PostgreSQL NUMERIC limits. Decimal parsing preserves precision. |
| Negative amount | Quarantine. Monetary amounts represent unsigned transaction magnitudes in this schema. |
| Simulation hour | When supplied, require a positive whole hour that fits PostgreSQL integer. PaySim requires a value on each row. |
| Transaction type | Normalize case and trim for category matching. PaySim has a fixed list. Uploads accept nonempty types unless an allowlist is supplied. |
| Currency | When present, normalize an alphabetic three-letter code. PaySim remains unspecified. |
| Original identity | Preserve sender, receiver and explicit source IDs as text. Quarantine collisions with a previously seen source ID. |
| Exact source duplicate | Classify later repeats of the entire parsed source row as duplicates, including a supplied source ID if present. Retain their original payload in quarantine. |
| Malformed records | Quarantine wrong-width records. For ambiguous CSV quoting, quarantine the consumed lines and fail the attempt because subsequent record boundaries cannot be verified. |
| Repeated ingestion | Reuse the dataset SHA-256 identity and record a skipped attempt after a successful load. |
| Evaluation labels | Require binary labels and exact one-to-one coverage of accepted or quarantined source IDs when a sidecar is supplied. Missing, repeated, or ambiguous links fail the run. |

High values, unusual payment amounts, negative balances, reconciliation differences, and repeated payments with distinct source identities remain eligible for audit analysis. Optional missing fields stay null. Balance diagnostics need the relevant opening and closing balances. Sender and receiver aggregations need stable account IDs, and temporal controls need a suitable observation window. PaySim provides simulation hours only.
