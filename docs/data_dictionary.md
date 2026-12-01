# PaySim data dictionary

PaySim represents simulated mobile-money transactions. CSV fields are imported as text to retain their original representations. The logical types below describe how the pipeline validates and interprets values.

| Column | Logical type | Meaning |
| --- | --- | --- |
| `step` | Integer | Simulation hour |
| `type` | Text | Simulator transaction category |
| `amount` | Decimal | Transaction amount in unspecified local currency |
| `nameOrig` | Text | Originating account identifier |
| `oldbalanceOrg` | Decimal | Origin balance before the event |
| `newbalanceOrig` | Decimal | Origin balance after the event |
| `nameDest` | Text | Destination account identifier |
| `oldbalanceDest` | Decimal | Destination balance before the event, with limited merchant coverage |
| `newbalanceDest` | Decimal | Destination balance after the event, with limited merchant coverage |
| `isFraud` | Integer | Simulator fraud label for evaluation |
| `isFlaggedFraud` | Integer | Simulator's existing flag for evaluation |
| `source_row_id` | Integer | Derived one-based CSV record ordinal, excluding the header |

[Publisher column notes](https://www.kaggle.com/datasets/ealaxi/paysim1)

The pipeline validates the header and numeric fields. Missing counts reflect empty CSV fields. Exact duplicates count occurrences beyond the first across all eleven original parsed fields, including labels and excluding the generated row ID. Unique account counts exclude missing identifiers. Amount statistics use numeric conversion, sample standard deviation, and continuous quartiles ordered P25, P50, P75.

`working_transactions.csv` contains the nine transaction columns and the row ID. `working_evaluation_labels.csv` contains the two labels and the same row ID. Source row IDs are stable for the same CSV byte stream and row order. Later evaluation can join on that ID after controls and scoring are run.
