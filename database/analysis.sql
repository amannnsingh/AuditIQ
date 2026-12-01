-- Compare the transaction mix within each dataset and reported currency.
SELECT dataset_id, currency, transaction_type, count(*) AS transactions,
       sum(amount) AS total_amount, avg(amount) AS mean_amount
FROM clean_transactions
GROUP BY dataset_id, currency, transaction_type
ORDER BY dataset_id, currency, transactions DESC;

-- Join summarized data to source metadata, then rank senders within each currency.
WITH ranked AS (
    SELECT dataset_id, currency, sender_id, transaction_count, total_amount,
           dense_rank() OVER (
               PARTITION BY dataset_id, currency ORDER BY total_amount DESC
           ) AS amount_rank
    FROM sender_transaction_summary
)
SELECT d.source_filename, r.*
FROM ranked r
JOIN datasets d USING (dataset_id)
WHERE r.amount_rank <= 10
ORDER BY r.dataset_id, r.currency, r.amount_rank, r.sender_id;

-- Accumulate volume across the observed simulation hours.
SELECT dataset_id, currency, simulation_hour, transaction_count,
       sum(transaction_count) OVER (
           PARTITION BY dataset_id, currency ORDER BY simulation_hour
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
       ) AS running_transactions
FROM hourly_transaction_summary
ORDER BY dataset_id, currency, simulation_hour;

-- Reconcile database loads and review quarantined issue categories.
SELECT * FROM etl_run_summary ORDER BY started_at DESC;
SELECT * FROM data_quality_issue_summary ORDER BY run_id, issue_count DESC;

-- Evaluation-only QA. Keep this query out of audit-engine input paths.
SELECT dataset_id, count(*) AS labels,
       count(*) FILTER (WHERE is_fraud) AS fraud_positive,
       count(*) FILTER (WHERE is_flagged_fraud) AS flagged_positive,
       count(*) FILTER (WHERE quarantine_issue_id IS NOT NULL) AS linked_to_quarantine
FROM evaluation_labels
GROUP BY dataset_id;
