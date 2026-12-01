"""Parameterized, bounded data access for the Streamlit workspace."""

from dataclasses import asdict, dataclass

from sqlalchemy import text

MAX_PAGE = 100
MAX_EXPORT = 5000


@dataclass(frozen=True)
class Scope:
    dataset_id: object
    audit_id: object = None
    scoring_id: object = None
    version: str = ""


@dataclass(frozen=True)
class Filters:
    types: tuple = ()
    start: int | None = None
    end: int | None = None
    categories: tuple = ()
    currency: str | None = None
    transaction: str = ""
    sender: str = ""
    receiver: str = ""
    minimum_score: int = 0
    rule: str = ""
    case_status: str = ""


def rows(connection, sql, parameters=None):
    return [dict(row) for row in connection.execute(text(sql), parameters or {}).mappings()]


def catalog(connection):
    return rows(connection, """
        WITH purposes AS (
            SELECT DISTINCT ON (dataset_id) dataset_id, purpose FROM (
                SELECT development_dataset_id AS dataset_id, 'Development' AS purpose FROM calibration_profiles
                UNION ALL SELECT dataset_id, 'Calibration' FROM calibration_profiles
                UNION ALL SELECT dataset_id, 'Holdout' FROM evaluation_runs
            ) entries ORDER BY dataset_id, purpose DESC
        )
        SELECT d.dataset_id, d.source_filename, d.source_kind, d.created_at,
            coalesce(p.purpose, CASE WHEN d.source_kind = 'upload' THEN 'Upload' ELSE 'PaySim' END) AS purpose,
            coalesce(l.valid_rows, 0) AS transactions, coalesce(l.rejected_rows, 0) AS rejected,
            coalesce(l.duplicate_rows, 0) AS duplicates, l.status AS quality_status,
            (SELECT min(t.simulation_hour) FROM clean_transactions t WHERE t.dataset_id = d.dataset_id) AS first_hour,
            (SELECT max(t.simulation_hour) FROM clean_transactions t WHERE t.dataset_id = d.dataset_id) AS last_hour,
            (SELECT count(*) FROM audit_runs a WHERE a.dataset_id = d.dataset_id AND a.status = 'completed') AS audits
        FROM datasets d LEFT JOIN purposes p USING (dataset_id)
        LEFT JOIN etl_runs l ON l.dataset_id = d.dataset_id AND l.status = 'loaded'
        ORDER BY CASE p.purpose WHEN 'Development' THEN 1 WHEN 'Holdout' THEN 2
                        WHEN 'Calibration' THEN 4 ELSE 3 END, d.created_at DESC
    """)


def audits(connection, dataset_id):
    return rows(connection, """
        SELECT run_id, started_at, status, calibration_profile_id, configuration_snapshot
        FROM audit_runs WHERE dataset_id = :dataset_id AND status = 'completed'
        ORDER BY started_at DESC
    """, {"dataset_id": dataset_id})


def scoring_runs(connection, dataset_id, audit_id):
    if audit_id is None:
        return []
    return rows(connection, """
        SELECT s.scoring_run_id, s.ended_at, s.status, p.configuration_version
        FROM risk_scoring_runs s JOIN risk_scoring_profiles p USING (profile_id)
        WHERE s.dataset_id = :dataset_id AND s.audit_run_id = :audit_id AND s.status = 'completed'
        ORDER BY s.ended_at DESC
    """, {"dataset_id": dataset_id, "audit_id": audit_id})


def resolve_scope(connection, dataset_id, audit_id=None, scoring_id=None):
    available = connection.execute(text("SELECT 1 FROM datasets WHERE dataset_id = :id"), {"id": dataset_id}).first()
    if not available:
        raise ValueError("Choose an available dataset.")
    if audit_id is not None and not any(str(row["run_id"]) == str(audit_id) for row in audits(connection, dataset_id)):
        raise ValueError("The audit run belongs to a different dataset or is incomplete.")
    allowed = scoring_runs(connection, dataset_id, audit_id)
    pick = next((row for row in allowed if str(row["scoring_run_id"]) == str(scoring_id)), None)
    if scoring_id is not None and pick is None:
        raise ValueError("The scoring run does not belong to the selected audit.")
    return Scope(dataset_id, audit_id, scoring_id, pick["configuration_version"] if pick else "")


def options(connection, scope):
    return rows(connection, """
        SELECT DISTINCT transaction_type, coalesce(currency, 'Unspecified') AS currency
        FROM clean_transactions WHERE dataset_id = :id ORDER BY 1, 2
    """, {"id": scope.dataset_id})


def scoped(scope, filters=Filters()):
    params = asdict(scope) | asdict(filters)
    query = """
        SELECT t.*, s.category, s.final_score, s.triggered_review_rules, s.diagnostic_rules, s.evaluated_rules,
               i.case_id, i.status AS case_status, i.priority AS case_priority
        FROM clean_transactions t
        LEFT JOIN risk_scores s ON s.dataset_id = t.dataset_id AND s.source_row_id = t.source_row_id
            AND s.scoring_run_id = CAST(:scoring_id AS uuid) AND s.audit_run_id = CAST(:audit_id AS uuid)
        LEFT JOIN investigations i ON i.dataset_id = t.dataset_id AND i.source_row_id = t.source_row_id
            AND i.scoring_run_id = s.scoring_run_id
    """
    conditions = ["t.dataset_id = :dataset_id"]
    if filters.types:
        conditions.append("t.transaction_type = ANY(:types)")
        params["types"] = list(filters.types)
    if filters.categories:
        conditions.append("s.category = ANY(:categories)")
        params["categories"] = list(filters.categories)
    for value, predicate in (
        (filters.start is not None, "t.simulation_hour >= :start"),
        (filters.end is not None, "t.simulation_hour <= :end"),
        (filters.currency, "coalesce(t.currency, 'Unspecified') = :currency"),
        (filters.transaction, "t.source_row_id = :transaction"),
        (filters.sender, "t.sender_id = :sender"),
        (filters.receiver, "t.receiver_id = :receiver"),
        (filters.minimum_score, "s.final_score >= :minimum_score"),
        (filters.rule, "(coalesce(s.triggered_review_rules, ARRAY[]::text[]) || "
                       "coalesce(s.diagnostic_rules, ARRAY[]::text[])) @> ARRAY[CAST(:rule AS text)]"),
        (filters.case_status == "No case", "i.status IS NULL"),
        (filters.case_status and filters.case_status != "No case", "i.status = :case_status"),
    ):
        if value:
            conditions.append(predicate)
    return query + " WHERE " + " AND ".join(conditions), params


def metrics(connection, scope, filters=Filters()):
    query, params = scoped(scope, filters)
    return rows(connection, f"""
        WITH selected AS ({query}),
        finding_rows AS (
            SELECT e.source_row_id, e.classification
            FROM audit_exceptions e JOIN selected s USING(dataset_id, source_row_id)
            WHERE e.run_id = CAST(:audit_id AS uuid)
        ),
        flagged AS (SELECT source_row_id, bool_and(classification = 'diagnostic') AS diagnostic_only
                    FROM finding_rows GROUP BY source_row_id)
        SELECT count(*) AS transactions, sum(amount) AS total_amount, avg(amount) AS average_amount,
               count(DISTINCT coalesce(currency, 'Unspecified')) AS currency_count,
               min(coalesce(currency, 'Unspecified')) AS currency,
               (SELECT count(*) FROM flagged) AS unique_flagged,
               (SELECT count(*) FROM flagged WHERE diagnostic_only) AS diagnostic_only,
               (SELECT count(*) FROM finding_rows) AS exceptions,
               count(*) FILTER (WHERE cardinality(triggered_review_rules) > 0) AS review_triggers,
               count(*) FILTER (WHERE category IN ('high', 'critical')) AS high_priority,
               count(*) FILTER (WHERE final_score IS NOT NULL) AS scored,
               count(*) FILTER (WHERE cardinality(evaluated_rules) > 0) AS evaluated
        FROM selected
    """, params)[0]


def breakdown(connection, scope, filters, kind):
    query, params = scoped(scope, filters)
    statements = {
        "hour": """SELECT simulation_hour, coalesce(currency, 'Unspecified') AS currency,
                    count(*) AS transactions, sum(amount) AS value FROM selected
                    WHERE simulation_hour IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""",
        "type": """SELECT transaction_type, coalesce(currency, 'Unspecified') AS currency,
                    count(*) AS transactions, sum(amount) AS value FROM selected GROUP BY 1, 2 ORDER BY 3 DESC""",
        "category": """SELECT category, count(*) AS transactions FROM selected
                        WHERE category IS NOT NULL GROUP BY 1 ORDER BY 2 DESC""",
        "score": """SELECT final_score AS score, count(*) AS transactions FROM selected
                     WHERE final_score IS NOT NULL GROUP BY 1 ORDER BY 1""",
        "type_risk": """SELECT transaction_type, category, count(*) AS transactions FROM selected
                         WHERE category IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""",
        "hour_risk": """SELECT simulation_hour, category, count(*) AS transactions FROM selected
                         WHERE simulation_hour IS NOT NULL AND category IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""",
        "overlap": """SELECT cardinality(triggered_review_rules) AS review_rules,
                       cardinality(diagnostic_rules) AS diagnostic_rules, count(*) AS transactions FROM selected
                       WHERE category IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 2""",
        "controls": """SELECT e.rule_id, e.classification, count(*) AS findings,
                        count(DISTINCT e.source_row_id) AS flagged
                        FROM audit_exceptions e JOIN selected s USING (dataset_id, source_row_id)
                        WHERE e.run_id = CAST(:audit_id AS uuid) GROUP BY 1, 2 ORDER BY 1, 2""",
        "diagnostics": """SELECT e.evidence->>'leg' AS leg, s.transaction_type,
                           count(*) AS findings, avg(abs((e.evidence->>'signed_residual')::numeric)) AS mean_abs_residual
                           FROM audit_exceptions e JOIN selected s USING(dataset_id, source_row_id)
                           WHERE e.run_id = CAST(:audit_id AS uuid) AND e.rule_id = 'R03'
                           GROUP BY 1, 2 ORDER BY 2, 1""",
        "senders": """SELECT sender_id AS account, coalesce(currency, 'Unspecified') AS currency, sum(amount) AS value
                       FROM selected GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2 LIMIT 10""",
        "receivers": """SELECT receiver_id AS account, coalesce(currency, 'Unspecified') AS currency, sum(amount) AS value
                         FROM selected GROUP BY 1, 2 ORDER BY 3 DESC, 1, 2 LIMIT 10""",
    }
    return rows(connection, f"WITH selected AS ({query}) {statements[kind]}", params)


def control_results(connection, scope):
    if scope.audit_id is None:
        return []
    return rows(connection, """
        SELECT rule_id, name, applicability_status AS status, eligible, evaluated, flagged,
               not_applicable, exception_count AS findings, flagged_pct_of_evaluated AS flagged_percent, reason
        FROM control_performance_summary WHERE run_id = :audit_id AND dataset_id = :dataset_id ORDER BY rule_id
    """, asdict(scope))


def queue(connection, scope, filters=Filters(), *, mode="All scored", sort="Highest score", page=0, limit=50):
    query, params = scoped(scope, filters)
    modes = {
        "All scored": "final_score IS NOT NULL",
        "Weighted review": "cardinality(triggered_review_rules) > 0",
        "Diagnostics only": "cardinality(diagnostic_rules) > 0 AND cardinality(triggered_review_rules) = 0",
        "High priority": "category IN ('high', 'critical')",
    }
    ordering = {"Highest score": "final_score DESC NULLS LAST", "Largest amount": "amount DESC",
                "Earliest hour": "simulation_hour ASC NULLS LAST", "Source row": 'source_row_id COLLATE "C"'}
    if not 0 <= page or not 1 <= limit <= MAX_EXPORT:
        raise ValueError("Invalid pagination.")
    order = ordering[sort]
    params.update(limit=limit, offset=page * limit)
    return rows(connection, f"""
        WITH selected AS ({query}) SELECT source_row_id, simulation_hour, transaction_type, amount, currency,
            sender_id, receiver_id, final_score, category, triggered_review_rules, diagnostic_rules, case_id,
            case_status, case_priority, count(*) OVER () AS matched
        FROM selected WHERE {modes[mode]} ORDER BY {order}, source_row_id COLLATE "C"
        LIMIT :limit OFFSET :offset
    """, params)


def transaction_detail(connection, scope, source_row_id):
    params = asdict(scope) | {"source_row_id": source_row_id}
    txn = rows(connection, """
        SELECT * FROM clean_transactions WHERE dataset_id = :dataset_id AND source_row_id = :source_row_id
    """, params)
    score = rows(connection, """
        SELECT final_score, category, raw_score, contributions, amount_cap_adjustment, overall_cap_adjustment,
               configuration_version, evaluated_rules, applicable_rules, explanation, triggered_review_rules, diagnostic_rules
        FROM risk_scores WHERE dataset_id = :dataset_id AND scoring_run_id = CAST(:scoring_id AS uuid)
        AND audit_run_id = CAST(:audit_id AS uuid) AND source_row_id = :source_row_id
    """, params)
    findings = rows(connection, """
        SELECT rule_id, finding_key, classification, observed_value, expected_value, threshold, explanation, evidence
        FROM audit_exceptions WHERE dataset_id = :dataset_id AND run_id = CAST(:audit_id AS uuid)
        AND source_row_id = :source_row_id ORDER BY rule_id, finding_key
    """, params)
    return {"transaction": txn[0] if txn else None, "score": score[0] if score else None, "findings": findings}


def calibration_choices(connection):
    return rows(connection, """
        SELECT p.profile_id, p.dataset_id, p.development_dataset_id, p.start_hour, p.end_hour, p.options, p.frozen_at,
               (SELECT count(*) FROM evaluation_runs e WHERE e.calibration_profile_id = p.profile_id) AS evaluations
        FROM calibration_profiles p WHERE frozen_at IS NOT NULL ORDER BY frozen_at DESC
    """)


def frozen_evaluations(connection):
    return rows(connection, """
        SELECT e.evaluation_run_id, e.dataset_id, e.audit_run_id, e.scoring_run_id, e.calibration_profile_id,
                e.prediction_fingerprint, e.evaluated_at, e.protocol, s.profile_id AS scoring_profile_id,
                p.configuration_version, c.start_hour AS calibration_start, c.end_hour AS calibration_end,
                (SELECT min(t.simulation_hour) FROM clean_transactions t WHERE t.dataset_id = c.development_dataset_id) AS development_start,
                (SELECT max(t.simulation_hour) FROM clean_transactions t WHERE t.dataset_id = c.development_dataset_id) AS development_end
        FROM evaluation_runs e JOIN risk_scoring_runs s USING (scoring_run_id)
        JOIN risk_scoring_profiles p USING (profile_id)
        JOIN calibration_profiles c ON c.profile_id = e.calibration_profile_id
        WHERE e.status = 'evaluated' ORDER BY e.evaluated_at DESC
    """)


def evaluation_metrics(connection, evaluation_id):
    data = {}
    for row in rows(connection, """
        SELECT family, metric_key, metrics FROM evaluation_metric_summary
        WHERE evaluation_run_id = :id ORDER BY family, metric_key
    """, {"id": evaluation_id}):
        data.setdefault(row["family"], {})[row["metric_key"]] = row["metrics"]
    return data
