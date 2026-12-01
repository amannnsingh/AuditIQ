CREATE TABLE audit_rules (
    rule_id text NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    name text NOT NULL,
    required_fields text[] NOT NULL,
    optional_fields text[] NOT NULL,
    PRIMARY KEY (rule_id, version)
);

CREATE TABLE calibration_profiles (
    profile_id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets,
    development_dataset_id uuid NOT NULL REFERENCES datasets,
    raw_sha256 text NOT NULL CHECK (raw_sha256 ~ '^[0-9a-f]{64}$'),
    start_hour integer NOT NULL CHECK (start_hour > 0),
    end_hour integer NOT NULL CHECK (end_hour >= start_hour),
    rows bigint NOT NULL CHECK (rows > 0),
    method text NOT NULL,
    configuration_version text NOT NULL,
    options jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    frozen_at timestamptz CHECK (frozen_at >= created_at),
    CHECK (dataset_id <> development_dataset_id)
);

CREATE TABLE calibration_thresholds (
    profile_id uuid NOT NULL REFERENCES calibration_profiles,
    transaction_type text NOT NULL,
    sample_count bigint NOT NULL CHECK (sample_count >= 0),
    p95 numeric,
    p99 numeric,
    q1 numeric,
    q3 numeric,
    iqr numeric,
    upper_fence numeric,
    PRIMARY KEY (profile_id, transaction_type),
    CHECK (q3 >= q1 AND iqr >= 0 AND p99 >= p95)
);

CREATE FUNCTION protect_frozen_calibration() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    is_frozen boolean;
BEGIN
    IF TG_TABLE_NAME = 'calibration_profiles' THEN
        IF OLD.frozen_at IS NOT NULL THEN
            RAISE EXCEPTION 'Frozen calibration profiles are immutable';
        END IF;
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
        RETURN NEW;
    END IF;
    IF TG_OP <> 'INSERT' THEN
        SELECT frozen_at IS NOT NULL INTO is_frozen FROM calibration_profiles
        WHERE profile_id = OLD.profile_id FOR UPDATE;
        IF is_frozen THEN RAISE EXCEPTION 'Frozen calibration thresholds are immutable'; END IF;
    END IF;
    IF TG_OP <> 'DELETE' THEN
        SELECT frozen_at IS NOT NULL INTO is_frozen FROM calibration_profiles
        WHERE profile_id = NEW.profile_id FOR UPDATE;
        IF is_frozen THEN RAISE EXCEPTION 'Frozen calibration thresholds are immutable'; END IF;
        RETURN NEW;
    END IF;
    RETURN OLD;
END
$$;
CREATE TRIGGER calibration_profile_guard BEFORE UPDATE OR DELETE ON calibration_profiles
FOR EACH ROW EXECUTE FUNCTION protect_frozen_calibration();
CREATE TRIGGER calibration_threshold_guard BEFORE INSERT OR UPDATE OR DELETE ON calibration_thresholds
FOR EACH ROW EXECUTE FUNCTION protect_frozen_calibration();

CREATE TABLE audit_runs (
    run_id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL REFERENCES datasets,
    calibration_profile_id uuid REFERENCES calibration_profiles,
    configuration_snapshot jsonb NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at timestamptz,
    duration_seconds double precision CHECK (duration_seconds >= 0),
    peak_memory_bytes bigint CHECK (peak_memory_bytes >= 0),
    status text NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    total_transactions bigint NOT NULL DEFAULT 0 CHECK (total_transactions >= 0),
    transactions_evaluated bigint NOT NULL DEFAULT 0 CHECK (transactions_evaluated BETWEEN 0 AND total_transactions),
    unique_flagged bigint NOT NULL DEFAULT 0 CHECK (unique_flagged BETWEEN 0 AND transactions_evaluated),
    total_exceptions bigint NOT NULL DEFAULT 0 CHECK (total_exceptions >= unique_flagged),
    error_reason text,
    UNIQUE (run_id, dataset_id),
    CHECK ((status = 'running' AND ended_at IS NULL AND duration_seconds IS NULL)
           OR (status <> 'running' AND ended_at IS NOT NULL AND ended_at >= started_at
               AND duration_seconds IS NOT NULL))
);
CREATE INDEX audit_runs_dataset_idx ON audit_runs (dataset_id, started_at DESC);

CREATE FUNCTION protect_audit_snapshot() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF ROW(NEW.run_id, NEW.dataset_id, NEW.calibration_profile_id, NEW.started_at, NEW.configuration_snapshot)
       IS DISTINCT FROM ROW(OLD.run_id, OLD.dataset_id, OLD.calibration_profile_id, OLD.started_at, OLD.configuration_snapshot)
       OR OLD.status <> 'running' THEN
        RAISE EXCEPTION 'Audit run identity, configuration, and completed runs are immutable';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER audit_snapshot_guard BEFORE UPDATE ON audit_runs
FOR EACH ROW EXECUTE FUNCTION protect_audit_snapshot();

CREATE TABLE audit_rule_results (
    run_id uuid NOT NULL REFERENCES audit_runs,
    rule_id text NOT NULL,
    rule_version integer NOT NULL,
    applicability_status text NOT NULL CHECK (applicability_status IN ('applicable', 'partial', 'not_applicable', 'disabled', 'error')),
    eligible bigint NOT NULL CHECK (eligible >= 0),
    evaluated bigint NOT NULL CHECK (evaluated BETWEEN 0 AND eligible),
    flagged bigint NOT NULL CHECK (flagged BETWEEN 0 AND evaluated),
    not_applicable bigint NOT NULL CHECK (not_applicable >= 0),
    exception_count bigint NOT NULL CHECK (exception_count >= flagged),
    reason text,
    duration_seconds double precision NOT NULL CHECK (duration_seconds >= 0),
    PRIMARY KEY (run_id, rule_id, rule_version),
    FOREIGN KEY (rule_id, rule_version) REFERENCES audit_rules
);

CREATE TABLE audit_exceptions (
    run_id uuid NOT NULL,
    dataset_id uuid NOT NULL,
    source_row_id text NOT NULL,
    rule_id text NOT NULL,
    rule_version integer NOT NULL,
    finding_key text NOT NULL,
    observed_value numeric NOT NULL,
    expected_value numeric,
    threshold numeric,
    explanation text NOT NULL,
    evidence jsonb NOT NULL,
    classification text NOT NULL CHECK (classification IN ('diagnostic', 'review')),
    PRIMARY KEY (run_id, rule_id, rule_version, source_row_id, finding_key),
    FOREIGN KEY (run_id, rule_id, rule_version) REFERENCES audit_rule_results,
    FOREIGN KEY (run_id, dataset_id) REFERENCES audit_runs (run_id, dataset_id),
    FOREIGN KEY (dataset_id, source_row_id) REFERENCES transactions
);
CREATE INDEX audit_exceptions_transaction_idx ON audit_exceptions (dataset_id, source_row_id);
CREATE INDEX audit_exceptions_run_class_idx ON audit_exceptions (run_id, classification);
