"""Build the public aggregate bundle from the existing local Audit IQ database."""
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text

from src.database import database_engine

SCOPES = {
    "Development": "4f368d48-f847-4cd2-a9a7-a828b27f1e25",
    "Holdout": "5502124d-8a1b-473d-adcd-fd4619325df9",
}
EVALUATION = "f7ad87bd-029f-4ed0-8725-bfa5ab7844fb"
FINGERPRINT = "3c35aa33bc84fd101aac27ef437552b43569d8e547f9825b80e436d520936639"
OUTPUT = Path(__file__).resolve().parent / "data" / "aggregates.json"


def rows(connection, query, **params):
    return [dict(row) for row in connection.execute(text(query), params).mappings()]


def cohort(connection, scope):
    ids, = rows(connection, """
        SELECT dataset_id, audit_run_id, scoring_run_id
        FROM bi_scope WHERE scope_key=:scope
    """, scope=scope)
    series = {}
    for key, column in (("types", "transaction_type"), ("hours", "simulation_hour")):
        series[key] = rows(connection, f"""
            SELECT {column}, count(*) AS transactions, sum(amount) AS recorded_value
            FROM bi_transactions WHERE dataset_id=:dataset
            GROUP BY 1 ORDER BY 1
        """, dataset=ids["dataset_id"])
    totals, = rows(connection, """
        SELECT count(*) AS transactions, sum(amount) AS recorded_value
        FROM bi_transactions WHERE dataset_id=:dataset
    """, dataset=ids["dataset_id"])
    for group in series.values():
        assert sum(row["transactions"] for row in group) == totals["transactions"]
        assert sum(row["recorded_value"] for row in group) == totals["recorded_value"]
    categories = rows(connection, """
        SELECT d.risk_category, count(*) AS transactions
        FROM bi_risk_scores s JOIN bi_risk_category d USING (category)
        WHERE s.scope_key=:scope GROUP BY d.risk_category,d.category_order ORDER BY d.category_order
    """, scope=scope)
    finding_scope, = rows(connection, """
        SELECT count(*) FILTER (WHERE review_trigger) AS weighted_review,
               count(*) FILTER (WHERE diagnostic_only) AS diagnostic_only,
               count(*) FILTER (WHERE NOT review_trigger AND NOT diagnostic_only) AS neither
        FROM bi_risk_scores WHERE scope_key=:scope
    """, scope=scope)
    assert sum(r["transactions"] for r in categories) == sum(finding_scope.values()) == totals["transactions"]
    controls = rows(connection, """
        SELECT c.rule_id,c.rule_name,x.execution_status,x.eligible,x.evaluated,x.not_applicable,
               x.flagged,x.exception_count
        FROM bi_control_execution x JOIN bi_control c USING (control_key)
        WHERE x.audit_run_id=:audit ORDER BY c.rule_id
    """, audit=ids["audit_run_id"])
    findings = rows(connection, """
        SELECT classification,count(*) AS findings
        FROM bi_audit_exceptions WHERE audit_run_id=:audit GROUP BY 1 ORDER BY 1
    """, audit=ids["audit_run_id"])
    assert len(controls) == 5
    assert sum(r["exception_count"] for r in controls) == sum(r["findings"] for r in findings)
    return dict(ids=ids, totals=totals, **series, categories=categories,
                transaction_disposition=finding_scope, controls=controls, findings=findings)


def snapshot(connection):
    if connection.exec_driver_sql("SELECT current_database()").scalar_one() != "audit_iq":
        raise ValueError("Expected the dedicated audit_iq database.")
    cohorts = {name: cohort(connection, scope) for name, scope in SCOPES.items()}
    check, = rows(connection, """
        SELECT DISTINCT prediction_fingerprint,evaluation_dataset_id
        FROM bi_evaluation WHERE evaluation_run_id=:run
    """, run=EVALUATION)
    assert check["prediction_fingerprint"] == FINGERPRINT
    assert check["evaluation_dataset_id"] == cohorts["Holdout"]["ids"]["dataset_id"]
    strategies = rows(connection, """
        SELECT metric_key,tp,fp,tn,fn,precision,recall,f1,lift,review_rate,value_coverage
        FROM bi_evaluation WHERE evaluation_run_id=:run AND family='strategy' ORDER BY 1
    """, run=EVALUATION)
    assert len(strategies) == 4
    for row in strategies:
        assert sum(row[key] for key in ("tp","fp","tn","fn")) == cohorts["Holdout"]["totals"]["transactions"]
    ranking, = rows(connection, """
        SELECT average_precision,roc_auc FROM bi_evaluation
        WHERE evaluation_run_id=:run AND family='ranking'
    """, run=EVALUATION)
    return {
        "provenance": {
            "dataset": "PaySim (ealaxi/paysim1)",
            "exported_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "evaluation_id": EVALUATION,
            "data_license": "CC BY-SA 4.0",
        },
        "cohorts": cohorts,
        "evaluation": {"strategies": strategies, "ranking": ranking},
    }


def encode(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"Unsupported aggregate type: {type(obj).__name__}")


def main():
    engine = database_engine()
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            result = snapshot(connection)
    finally:
        engine.dispose()
    OUTPUT.write_text(json.dumps(result, default=encode, indent=2) + "\n", encoding="utf-8")
    print(f"Verified aggregate export: {OUTPUT.name} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
