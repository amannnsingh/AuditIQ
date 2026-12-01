CREATE FUNCTION protect_released_holdout_labels() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    release_status text;
BEGIN
    IF TG_OP <> 'INSERT' THEN
        SELECT status INTO release_status FROM evaluation_runs
        WHERE dataset_id = OLD.dataset_id FOR SHARE;
        IF FOUND THEN RAISE EXCEPTION 'Holdout evaluation labels are immutable'; END IF;
        IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    END IF;
    SELECT status INTO release_status FROM evaluation_runs
    WHERE dataset_id = NEW.dataset_id FOR SHARE;
    IF FOUND AND (TG_OP <> 'INSERT' OR release_status <> 'frozen') THEN
        RAISE EXCEPTION 'Holdout label release is closed';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER released_holdout_label_guard BEFORE INSERT OR UPDATE OR DELETE ON evaluation_labels
FOR EACH ROW EXECUTE FUNCTION protect_released_holdout_labels();
