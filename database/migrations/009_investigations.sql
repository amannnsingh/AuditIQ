CREATE TABLE investigations (
    case_id uuid PRIMARY KEY,
    dataset_id uuid NOT NULL,
    audit_run_id uuid NOT NULL,
    scoring_run_id uuid NOT NULL,
    source_row_id text NOT NULL,
    status text NOT NULL DEFAULT 'New'
        CHECK (status IN ('New', 'Under review', 'Escalated', 'Resolved')),
    priority text NOT NULL CHECK (priority IN ('Routine', 'Standard', 'High', 'Urgent')),
    reviewer text NOT NULL CHECK (length(btrim(reviewer)) BETWEEN 1 AND 80),
    resolution text CHECK (resolution IN (
        'Explained exception', 'Data quality concern', 'Further investigation required', 'No action required'
    )),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    version integer NOT NULL DEFAULT 1 CHECK (version > 0),
    UNIQUE (scoring_run_id, source_row_id),
    FOREIGN KEY (scoring_run_id, dataset_id, audit_run_id)
        REFERENCES risk_scoring_runs (scoring_run_id, dataset_id, audit_run_id),
    FOREIGN KEY (scoring_run_id, source_row_id) REFERENCES risk_scores,
    FOREIGN KEY (dataset_id, source_row_id) REFERENCES transactions,
    CHECK ((status = 'Resolved') = (resolution IS NOT NULL)),
    CHECK (updated_at >= created_at)
);

CREATE TABLE investigation_events (
    event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES investigations,
    event_type text NOT NULL CHECK (event_type IN (
        'Case created', 'Status changed', 'Note added', 'Priority changed', 'Reviewer changed', 'Case resolved'
    )),
    reviewer text NOT NULL CHECK (length(btrim(reviewer)) BETWEEN 1 AND 80),
    details jsonb NOT NULL,
    note text CHECK (note IS NULL OR length(btrim(note)) BETWEEN 1 AND 4000),
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK ((event_type = 'Note added') = (note IS NOT NULL))
);

CREATE INDEX investigations_scope_status_idx ON investigations
    (dataset_id, audit_run_id, scoring_run_id, status, priority);
CREATE INDEX investigation_events_history_idx ON investigation_events (case_id, event_id);

CREATE FUNCTION protect_investigation_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Investigation events are append-only';
END
$$;
CREATE TRIGGER investigation_events_append_only BEFORE UPDATE OR DELETE ON investigation_events
FOR EACH ROW EXECUTE FUNCTION protect_investigation_history();
