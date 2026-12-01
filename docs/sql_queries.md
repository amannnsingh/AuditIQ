# Analytical SQL examples

Run the examples against the dedicated database after applying migrations and loading a dataset.

```powershell
psql -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -f database/analysis.sql
```

Start with a grouped query to compare transaction categories within each dataset and currency:

```sql
SELECT dataset_id, currency, transaction_type, count(*) AS transaction_count,
       sum(amount) AS total_amount
FROM clean_transactions
GROUP BY dataset_id, currency, transaction_type;
```

Use a CTE and DENSE_RANK to find the ten highest sender amount ranks. Joining datasets adds the input filename:

```sql
WITH ranked AS (
    SELECT dataset_id, currency, sender_id, total_amount,
           dense_rank() OVER (
               PARTITION BY dataset_id, currency ORDER BY total_amount DESC
           ) AS amount_rank
    FROM sender_transaction_summary
)
SELECT d.source_filename, r.*
FROM ranked r
JOIN datasets d USING (dataset_id)
WHERE r.amount_rank <= 10;
```

[The SQL file](../database/analysis.sql) also includes a running hourly total, ETL run reconciliation, and issue counts. Its last query is evaluation-only and reports source label prevalence separately.
