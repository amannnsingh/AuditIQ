CREATE TABLE risk_scoring_profiles (
    profile_id uuid PRIMARY KEY,
    configuration_version text NOT NULL,
    configuration jsonb NOT NULL,
    configuration_sha256 text NOT NULL UNIQUE CHECK (configuration_sha256 ~ '^[0-9a-f]{64}$'),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE risk_scoring_runs (
    scoring_run_id uuid PRIMARY KEY,
    audit_run_id uuid NOT NULL,
    dataset_id uuid NOT NULL,
    profile_id uuid NOT NULL REFERENCES risk_scoring_profiles,
    configuration_snapshot jsonb NOT NULL,
    configuration_sha256 text NOT NULL CHECK (configuration_sha256 ~ '^[0-9a-f]{64}$'),
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    ended_at timestamptz,
    status text NOT NULL CHECK (status IN ('running', 'completed')),
    rows bigint NOT NULL DEFAULT 0 CHECK (rows >= 0),
    maximum_attainable_score integer NOT NULL CHECK (maximum_attainable_score BETWEEN 0 AND 100),
    duration_seconds double precision CHECK (duration_seconds >= 0),
    peak_client_bytes bigint CHECK (peak_client_bytes >= 0),
    UNIQUE (scoring_run_id, dataset_id, audit_run_id),
    FOREIGN KEY (audit_run_id, dataset_id) REFERENCES audit_runs (run_id, dataset_id),
    CHECK ((status = 'running' AND ended_at IS NULL AND duration_seconds IS NULL)
        OR (status = 'completed' AND ended_at >= started_at AND ended_at IS NOT NULL AND duration_seconds IS NOT NULL))
);

CREATE TABLE risk_scores (
    scoring_run_id uuid NOT NULL,
    dataset_id uuid NOT NULL,
    audit_run_id uuid NOT NULL,
    source_row_id text NOT NULL,
    raw_score integer NOT NULL CHECK (raw_score >= 0),
    amount_cap_adjustment integer NOT NULL CHECK (amount_cap_adjustment BETWEEN 0 AND raw_score),
    overall_cap_adjustment integer NOT NULL CHECK (overall_cap_adjustment BETWEEN 0 AND raw_score - amount_cap_adjustment),
    final_score integer NOT NULL CHECK (final_score BETWEEN 0 AND 100),
    category text NOT NULL CHECK (category IN ('not_evaluated', 'no_review_trigger', 'low', 'medium', 'high', 'critical')),
    triggered_review_rules text[] NOT NULL,
    diagnostic_rules text[] NOT NULL,
    evaluated_rules text[] NOT NULL,
    applicable_rules text[] NOT NULL,
    evaluated_control_count integer GENERATED ALWAYS AS (cardinality(evaluated_rules)) STORED,
    applicable_control_count integer GENERATED ALWAYS AS (cardinality(applicable_rules)) STORED,
    contributions jsonb NOT NULL,
    configuration_version text NOT NULL,
    explanation text NOT NULL,
    PRIMARY KEY (scoring_run_id, source_row_id),
    FOREIGN KEY (scoring_run_id, dataset_id, audit_run_id)
        REFERENCES risk_scoring_runs (scoring_run_id, dataset_id, audit_run_id),
    FOREIGN KEY (dataset_id, source_row_id) REFERENCES transactions,
    CHECK (final_score = raw_score - amount_cap_adjustment - overall_cap_adjustment),
    CHECK (evaluated_rules <@ applicable_rules AND triggered_review_rules <@ evaluated_rules
           AND diagnostic_rules <@ evaluated_rules),
    CHECK ((final_score = 0) = (category IN ('not_evaluated', 'no_review_trigger')))
);

CREATE TABLE evaluation_runs (
    evaluation_run_id uuid PRIMARY KEY,
    scoring_run_id uuid NOT NULL UNIQUE,
    dataset_id uuid NOT NULL UNIQUE,
    audit_run_id uuid NOT NULL,
    calibration_profile_id uuid NOT NULL REFERENCES calibration_profiles,
    audit_configuration_sha256 text NOT NULL CHECK (audit_configuration_sha256 ~ '^[0-9a-f]{64}$'),
    scoring_configuration_sha256 text NOT NULL CHECK (scoring_configuration_sha256 ~ '^[0-9a-f]{64}$'),
    raw_source_sha256 text NOT NULL CHECK (raw_source_sha256 ~ '^[0-9a-f]{64}$'),
    prediction_fingerprint text NOT NULL CHECK (prediction_fingerprint ~ '^[0-9a-f]{64}$'),
    protocol jsonb NOT NULL,
    rows bigint NOT NULL CHECK (rows > 0),
    frozen_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    labels_loaded_at timestamptz,
    label_fingerprint text CHECK (label_fingerprint ~ '^[0-9a-f]{64}$'),
    evaluated_at timestamptz,
    label_load_seconds double precision CHECK (label_load_seconds >= 0),
    evaluation_seconds double precision CHECK (evaluation_seconds >= 0),
    label_peak_client_bytes bigint CHECK (label_peak_client_bytes >= 0),
    evaluation_peak_client_bytes bigint CHECK (evaluation_peak_client_bytes >= 0),
    status text NOT NULL CHECK (status IN ('frozen', 'labels_loaded', 'evaluated')),
    FOREIGN KEY (scoring_run_id, dataset_id, audit_run_id)
        REFERENCES risk_scoring_runs (scoring_run_id, dataset_id, audit_run_id),
    CHECK ((status = 'frozen' AND labels_loaded_at IS NULL AND label_fingerprint IS NULL AND evaluated_at IS NULL)
        OR (status = 'labels_loaded' AND labels_loaded_at >= frozen_at AND label_fingerprint IS NOT NULL AND evaluated_at IS NULL)
        OR (status = 'evaluated' AND labels_loaded_at >= frozen_at AND label_fingerprint IS NOT NULL AND evaluated_at >= labels_loaded_at)),
    CHECK ((labels_loaded_at IS NULL) = (label_fingerprint IS NULL)),
    CHECK ((status = 'evaluated') = (evaluated_at IS NOT NULL))
);

CREATE TABLE evaluation_metrics (
    evaluation_run_id uuid NOT NULL REFERENCES evaluation_runs,
    family text NOT NULL,
    metric_key text NOT NULL,
    metrics jsonb NOT NULL,
    PRIMARY KEY (evaluation_run_id, family, metric_key)
);

CREATE INDEX risk_runs_dataset_idx ON risk_scoring_runs (dataset_id, started_at DESC);
CREATE INDEX risk_scores_dataset_transaction_idx ON risk_scores (dataset_id, source_row_id);
CREATE INDEX risk_scores_rank_idx ON risk_scores (scoring_run_id, final_score DESC, source_row_id COLLATE "C");

CREATE FUNCTION protect_risk_history() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    parent_status text;
BEGIN
    IF TG_OP = 'DELETE' OR TG_TABLE_NAME = 'risk_scoring_profiles' THEN
        RAISE EXCEPTION 'Risk and evaluation history is immutable';
    ELSIF TG_TABLE_NAME = 'risk_scoring_runs' THEN
        IF OLD.status <> 'running' OR NEW.status <> 'completed'
           OR (to_jsonb(NEW) - ARRAY['status','ended_at','rows','duration_seconds','peak_client_bytes'])
              IS DISTINCT FROM
              (to_jsonb(OLD) - ARRAY['status','ended_at','rows','duration_seconds','peak_client_bytes']) THEN
            RAISE EXCEPTION 'Risk run configuration and completed history are immutable';
        END IF;
    ELSIF TG_TABLE_NAME = 'risk_scores' THEN
        IF TG_OP = 'UPDATE' THEN RAISE EXCEPTION 'Risk score evidence is immutable'; END IF;
        SELECT status INTO parent_status FROM risk_scoring_runs
        WHERE scoring_run_id = NEW.scoring_run_id FOR SHARE;
        IF parent_status IS DISTINCT FROM 'running' THEN RAISE EXCEPTION 'Risk run is closed'; END IF;
    ELSIF TG_TABLE_NAME = 'evaluation_runs' THEN
        IF NOT ((OLD.status = 'frozen' AND NEW.status = 'labels_loaded')
                OR (OLD.status = 'labels_loaded' AND NEW.status = 'evaluated'))
           OR (to_jsonb(NEW) - ARRAY['status','labels_loaded_at','label_fingerprint','evaluated_at','label_load_seconds',
                                   'evaluation_seconds','label_peak_client_bytes','evaluation_peak_client_bytes'])
              IS DISTINCT FROM
              (to_jsonb(OLD) - ARRAY['status','labels_loaded_at','label_fingerprint','evaluated_at','label_load_seconds',
                                   'evaluation_seconds','label_peak_client_bytes','evaluation_peak_client_bytes'])
           OR (OLD.status = 'labels_loaded' AND
               ROW(NEW.labels_loaded_at, NEW.label_fingerprint, NEW.label_load_seconds, NEW.label_peak_client_bytes)
               IS DISTINCT FROM
               ROW(OLD.labels_loaded_at, OLD.label_fingerprint, OLD.label_load_seconds, OLD.label_peak_client_bytes)) THEN
            RAISE EXCEPTION 'Frozen predictions and completed evaluation history are immutable';
        END IF;
    ELSIF TG_TABLE_NAME = 'evaluation_metrics' THEN
        IF TG_OP = 'UPDATE' THEN RAISE EXCEPTION 'Evaluation metrics are immutable'; END IF;
        SELECT status INTO parent_status FROM evaluation_runs
        WHERE evaluation_run_id = NEW.evaluation_run_id FOR SHARE;
        IF parent_status IS DISTINCT FROM 'labels_loaded' THEN RAISE EXCEPTION 'Evaluation is closed'; END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER risk_profile_guard BEFORE UPDATE OR DELETE ON risk_scoring_profiles
FOR EACH ROW EXECUTE FUNCTION protect_risk_history();
CREATE TRIGGER risk_run_guard BEFORE UPDATE OR DELETE ON risk_scoring_runs
FOR EACH ROW EXECUTE FUNCTION protect_risk_history();
CREATE TRIGGER risk_scores_guard BEFORE INSERT OR UPDATE OR DELETE ON risk_scores
FOR EACH ROW EXECUTE FUNCTION protect_risk_history();
CREATE TRIGGER evaluation_run_guard BEFORE UPDATE OR DELETE ON evaluation_runs
FOR EACH ROW EXECUTE FUNCTION protect_risk_history();
CREATE TRIGGER evaluation_metric_guard BEFORE INSERT OR UPDATE OR DELETE ON evaluation_metrics
FOR EACH ROW EXECUTE FUNCTION protect_risk_history();
