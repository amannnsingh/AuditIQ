CREATE TABLE datasets (
    dataset_id uuid PRIMARY KEY,
    source_sha256 text NOT NULL UNIQUE CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    source_filename text NOT NULL,
    source_kind text NOT NULL CHECK (source_kind IN ('paysim', 'upload')),
    mapping jsonb NOT NULL,
    allowed_types jsonb,
    evaluation_sha256 text CHECK (evaluation_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE etl_runs (
    run_id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets,
    started_at timestamptz NOT NULL,
    ended_at timestamptz,
    duration_seconds double precision CHECK (duration_seconds >= 0),
    status text NOT NULL CHECK (status IN ('running', 'loaded', 'skipped', 'failed')),
    input_rows bigint NOT NULL DEFAULT 0 CHECK (input_rows >= 0),
    valid_rows bigint NOT NULL DEFAULT 0 CHECK (valid_rows >= 0),
    rejected_rows bigint NOT NULL DEFAULT 0 CHECK (rejected_rows >= 0),
    duplicate_rows bigint NOT NULL DEFAULT 0 CHECK (duplicate_rows >= 0),
    inserted_rows bigint NOT NULL DEFAULT 0 CHECK (inserted_rows >= 0),
    skipped_rows bigint NOT NULL DEFAULT 0 CHECK (skipped_rows >= 0),
    error_code text,
    UNIQUE (dataset_id, run_id),
    CHECK (input_rows = valid_rows + rejected_rows + duplicate_rows),
    CHECK (valid_rows = inserted_rows + skipped_rows),
    CHECK ((status = 'running' AND ended_at IS NULL AND duration_seconds IS NULL)
           OR (status <> 'running' AND ended_at IS NOT NULL
               AND ended_at >= started_at AND duration_seconds IS NOT NULL)),
    CHECK ((status = 'loaded' AND skipped_rows = 0) OR (status <> 'loaded' AND inserted_rows = 0))
);

CREATE UNIQUE INDEX one_successful_load_per_dataset ON etl_runs (dataset_id) WHERE status = 'loaded';
CREATE INDEX etl_runs_dataset_started_idx ON etl_runs (dataset_id, started_at DESC);

CREATE TABLE transactions (
    dataset_id uuid NOT NULL,
    run_id uuid NOT NULL,
    source_row_id text NOT NULL CHECK (btrim(source_row_id) <> ''),
    simulation_hour integer CHECK (simulation_hour > 0),
    transaction_type text NOT NULL CHECK (btrim(transaction_type) <> ''),
    amount numeric NOT NULL CHECK (amount >= 0 AND amount < 'Infinity'::numeric),
    currency text CHECK (currency ~ '^[A-Z]{3}$'),
    sender_id text NOT NULL CHECK (btrim(sender_id) <> ''),
    receiver_id text NOT NULL CHECK (btrim(receiver_id) <> ''),
    sender_opening_balance numeric CHECK (sender_opening_balance > '-Infinity'::numeric AND sender_opening_balance < 'Infinity'::numeric),
    sender_closing_balance numeric CHECK (sender_closing_balance > '-Infinity'::numeric AND sender_closing_balance < 'Infinity'::numeric),
    receiver_opening_balance numeric CHECK (receiver_opening_balance > '-Infinity'::numeric AND receiver_opening_balance < 'Infinity'::numeric),
    receiver_closing_balance numeric CHECK (receiver_closing_balance > '-Infinity'::numeric AND receiver_closing_balance < 'Infinity'::numeric),
    PRIMARY KEY (dataset_id, source_row_id),
    FOREIGN KEY (dataset_id, run_id) REFERENCES etl_runs (dataset_id, run_id)
);

CREATE INDEX transactions_hour_idx ON transactions (dataset_id, simulation_hour);
CREATE INDEX transactions_type_idx ON transactions (dataset_id, transaction_type);
CREATE INDEX transactions_sender_idx ON transactions (dataset_id, sender_id, simulation_hour);
CREATE INDEX transactions_receiver_idx ON transactions (dataset_id, receiver_id, simulation_hour);

CREATE TABLE data_quality_issues (
    issue_id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL,
    run_id uuid NOT NULL,
    record_number bigint NOT NULL CHECK (record_number > 0),
    source_row_id text,
    field text NOT NULL,
    reason text NOT NULL,
    severity text NOT NULL CHECK (severity IN ('error', 'warning')),
    raw_record text,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (dataset_id, run_id) REFERENCES etl_runs (dataset_id, run_id),
    UNIQUE (dataset_id, source_row_id, issue_id)
);

CREATE INDEX data_quality_issues_run_idx ON data_quality_issues (dataset_id, run_id, record_number);

CREATE TABLE evaluation_labels (
    dataset_id uuid NOT NULL,
    source_row_id text NOT NULL,
    is_fraud boolean NOT NULL,
    is_flagged_fraud boolean NOT NULL,
    transaction_source_row_id text,
    quarantine_issue_id uuid,
    PRIMARY KEY (dataset_id, source_row_id),
    FOREIGN KEY (dataset_id, transaction_source_row_id) REFERENCES transactions,
    FOREIGN KEY (dataset_id, source_row_id, quarantine_issue_id)
        REFERENCES data_quality_issues (dataset_id, source_row_id, issue_id),
    CHECK (num_nonnulls(transaction_source_row_id, quarantine_issue_id) = 1),
    CHECK (transaction_source_row_id IS NULL OR transaction_source_row_id = source_row_id)
);
