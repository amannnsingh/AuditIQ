-- Run with psql -v dataset_id=<uuid> -f database/eda_queries.sql.
-- Python executes the same named blocks against one read-only snapshot.
-- name: overview
SELECT count(*) AS rows, count(DISTINCT source_row_id) AS source_ids,
       count(DISTINCT sender_id) AS senders, count(DISTINCT receiver_id) AS receivers,
       sum(amount) AS total_amount, min(simulation_hour) AS first_hour, max(simulation_hour) AS last_hour,
       count(*) FILTER (WHERE amount = 0) AS zero_amounts,
       count(*) FILTER (WHERE receiver_id LIKE 'M%') AS merchant_receiver_rows
FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid;

-- name: transaction_types
SELECT transaction_type, count(*) AS rows, sum(amount) AS total_amount, avg(amount) AS average_amount,
       min(amount) AS minimum, max(amount) AS maximum,
       percentile_cont(.25) WITHIN GROUP (ORDER BY amount) AS q1,
       percentile_cont(.5) WITHIN GROUP (ORDER BY amount) AS median,
       percentile_cont(.75) WITHIN GROUP (ORDER BY amount) AS q3,
       percentile_cont(.95) WITHIN GROUP (ORDER BY amount) AS p95,
       percentile_cont(.99) WITHIN GROUP (ORDER BY amount) AS p99
FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid
GROUP BY transaction_type ORDER BY transaction_type;

-- name: hourly
WITH hourly AS (
    SELECT simulation_hour, count(*) AS rows, sum(amount) AS total_amount, avg(amount) AS average_amount,
           percentile_cont(.5) WITHIN GROUP (ORDER BY amount) AS median
    FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid
    GROUP BY simulation_hour
), compared AS (
    SELECT *, lag(rows) OVER (ORDER BY simulation_hour) AS prior_rows,
           lag(simulation_hour) OVER (ORDER BY simulation_hour) AS prior_hour,
           sum(total_amount) OVER (ORDER BY simulation_hour ROWS UNBOUNDED PRECEDING) AS cumulative_amount
    FROM hourly
)
SELECT simulation_hour, rows, total_amount, average_amount, median, cumulative_amount,
       CASE WHEN simulation_hour = prior_hour + 1 THEN rows - prior_rows END AS volume_change,
       CASE WHEN simulation_hour = prior_hour + 1
            THEN 100.0 * (rows - prior_rows) / NULLIF(prior_rows, 0) END AS volume_change_pct
FROM compared ORDER BY simulation_hour;

-- name: hour_by_type
SELECT simulation_hour, transaction_type, count(*) AS rows, sum(amount) AS total_amount
FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid
GROUP BY simulation_hour, transaction_type ORDER BY simulation_hour, transaction_type;

-- name: accounts
WITH source AS (
    SELECT * FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid
), grouped AS (
    SELECT 'sender' AS side, sender_id AS account_id, count(*) AS rows,
           sum(amount) AS total_amount, avg(amount) AS average_amount, max(amount) AS maximum_amount,
           count(DISTINCT receiver_id) AS counterparties
    FROM source GROUP BY sender_id
    UNION ALL
    SELECT 'receiver', receiver_id, count(*), sum(amount), avg(amount), max(amount),
           count(DISTINCT sender_id)
    FROM source GROUP BY receiver_id
)
SELECT *, 100 * total_amount / NULLIF(sum(total_amount) OVER (PARTITION BY side), 0) AS share_pct,
       row_number() OVER (PARTITION BY side ORDER BY total_amount DESC, account_id COLLATE "C") AS value_rank,
       row_number() OVER (PARTITION BY side ORDER BY rows DESC, account_id COLLATE "C") AS frequency_rank,
       100 * sum(total_amount) OVER (
           PARTITION BY side ORDER BY total_amount DESC, account_id COLLATE "C" ROWS UNBOUNDED PRECEDING
       ) / NULLIF(sum(total_amount) OVER (PARTITION BY side), 0) AS cumulative_share_pct
FROM grouped ORDER BY side, value_rank;

-- name: pairs
SELECT sender_id, receiver_id, count(*) AS rows, sum(amount) AS total_amount,
       count(DISTINCT simulation_hour) AS active_hours,
       count(*) FILTER (WHERE transaction_type = 'PAYMENT') AS payment_rows
FROM clean_transactions WHERE dataset_id = :'dataset_id'::uuid
GROUP BY sender_id, receiver_id HAVING count(*) > 1
ORDER BY rows DESC, sender_id, receiver_id;

-- name: repeated_payments
SELECT sender_id, receiver_id, count(*) AS rows, sum(amount) AS total_amount,
       min(simulation_hour) AS first_hour, max(simulation_hour) AS last_hour
FROM clean_transactions
WHERE dataset_id = :'dataset_id'::uuid AND transaction_type = 'PAYMENT'
GROUP BY sender_id, receiver_id HAVING count(*) > 1
ORDER BY rows DESC, sender_id, receiver_id;
