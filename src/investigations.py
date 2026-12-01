"""Transactional investigation cases and append-only change history."""

import json
from uuid import uuid4

from sqlalchemy import text

from src.workspace import rows

STATUSES = ("New", "Under review", "Escalated", "Resolved")
PRIORITIES = ("Routine", "Standard", "High", "Urgent")
RESOLUTIONS = ("Explained exception", "Data quality concern", "Further investigation required", "No action required")


def require_scored_scope(scope):
    if not scope.scoring_id or not scope.audit_id:
        raise ValueError("Select a completed scoring run.")


def get_case(connection, scope, source_row_id):
    found = rows(connection, """
        SELECT * FROM investigations WHERE dataset_id = :dataset AND audit_run_id = CAST(:audit AS uuid)
        AND scoring_run_id = CAST(:score AS uuid) AND source_row_id = :source_id
    """, {"dataset": scope.dataset_id, "audit": scope.audit_id, "score": scope.scoring_id,
           "source_id": source_row_id})
    return found[0] if found else None


def history(connection, scope, case_id):
    return rows(connection, """
        SELECT e.event_id, e.event_type, e.reviewer, e.created_at, e.note, e.details
        FROM investigation_events e JOIN investigations i USING (case_id)
        WHERE i.case_id = :case_id AND i.dataset_id = :dataset AND i.audit_run_id = :audit
          AND i.scoring_run_id = :score ORDER BY e.event_id DESC
    """, {"case_id": case_id, "dataset": scope.dataset_id, "audit": scope.audit_id, "score": scope.scoring_id})


def validate_fields(reviewer, priority, status, resolution, note):
    reviewer, note = reviewer.strip(), note.strip()
    if not 1 <= len(reviewer) <= 80 or len(note) > 4000 or "\x00" in reviewer or "\x00" in note:
        raise ValueError("Use a reviewer name of 1–80 characters and a note of at most 4,000 characters.")
    if status not in STATUSES or priority not in PRIORITIES:
        raise ValueError("Choose a valid status and priority.")
    if (status == "Resolved" and resolution not in RESOLUTIONS) or (status != "Resolved" and resolution):
        raise ValueError("Choose a resolution category only when resolving a case.")
    return reviewer, note


def event(connection, case_id, reviewer, kind, details, note=None):
    connection.execute(text("""
        INSERT INTO investigation_events (case_id, reviewer, event_type, details, note)
        VALUES (:case_id, :reviewer, :kind, CAST(:details AS jsonb), :note)
    """), {"case_id": case_id, "reviewer": reviewer, "kind": kind, "details": json.dumps(details), "note": note})


def create_case(engine, scope, source_row_id, reviewer, priority, note=""):
    require_scored_scope(scope)
    reviewer, note = validate_fields(reviewer, priority, "New", None, note)
    case_id = uuid4()
    with engine.begin() as connection:
        created = connection.execute(text("""
            INSERT INTO investigations (case_id, dataset_id, audit_run_id, scoring_run_id, source_row_id, reviewer, priority)
            SELECT :case_id, dataset_id, audit_run_id, scoring_run_id, source_row_id, :reviewer, :priority
            FROM risk_scores WHERE dataset_id = :dataset AND audit_run_id = :audit
              AND scoring_run_id = :score AND source_row_id = :source_id
            ON CONFLICT (scoring_run_id, source_row_id) DO NOTHING RETURNING case_id
        """), {"case_id": case_id, "dataset": scope.dataset_id, "audit": scope.audit_id, "score": scope.scoring_id,
               "source_id": source_row_id, "reviewer": reviewer, "priority": priority}).scalar_one_or_none()
        if created is None:
            existing = get_case(connection, scope, source_row_id)
            if not existing:
                raise ValueError("That transaction is unavailable in the selected scoring run.")
            raise ValueError("A case already exists for this transaction and scoring run.")
        event(connection, case_id, reviewer, "Case created", {"status": "New", "priority": priority})
        if note:
            event(connection, case_id, reviewer, "Note added", {}, note)
    return case_id


def update_case(engine, scope, case_id, version, reviewer, priority, status, resolution, note=""):
    require_scored_scope(scope)
    reviewer, note = validate_fields(reviewer, priority, status, resolution, note)
    keys = {"id": case_id, "dataset": scope.dataset_id, "audit": scope.audit_id, "score": scope.scoring_id}
    with engine.begin() as connection:
        old = connection.execute(text("""
            SELECT * FROM investigations WHERE case_id = :id AND dataset_id = :dataset
              AND audit_run_id = :audit AND scoring_run_id = :score FOR UPDATE
        """), keys).mappings().one_or_none()
        if old is None or old["version"] != version:
            raise ValueError("This case changed or is outside the selection. Reload it before saving.")
        fields = {"reviewer": reviewer, "priority": priority, "status": status, "resolution": resolution}
        changes = {field: {"from": old[field], "to": value} for field, value in fields.items() if value != old[field]}
        if not changes and not note:
            return False
        connection.execute(text("""
            UPDATE investigations SET reviewer = :reviewer, priority = :priority, status = :status,
              resolution = :resolution, version = version + 1, updated_at = clock_timestamp()
            WHERE case_id = :id
        """), keys | fields)
        for field, kind in (("status", "Status changed"), ("priority", "Priority changed"),
                            ("reviewer", "Reviewer changed")):
            if field in changes:
                event(connection, case_id, reviewer, kind, changes[field])
        if status == "Resolved" and ("resolution" in changes or "status" in changes):
            event(connection, case_id, reviewer, "Case resolved", {"category": resolution})
        if note:
            event(connection, case_id, reviewer, "Note added", {}, note)
        return True
