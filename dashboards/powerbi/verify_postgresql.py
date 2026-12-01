"""Verify approved PostgreSQL reporting results and optionally export a private Desktop QA snapshot."""
import argparse
import csv
import json
from pathlib import Path
from time import perf_counter
from uuid import UUID

from sqlalchemy import text

from build_model import ROOT, TABLES
from src.database import database_engine
from src.evaluation import get_evaluation, verify_frozen_predictions
from src.risk import REPORTS as RISK_REPORTS

EVALUATION = UUID("f7ad87bd-029f-4ed0-8725-bfa5ab7844fb")


def verify(connection, snapshot=None):
    current = connection.execute(text("SELECT current_database()")).scalar_one()
    if current != "audit_iq":
        raise ValueError("Run Power BI verification only against the dedicated audit_iq database.")
    evaluation = get_evaluation(connection,EVALUATION)
    verify_frozen_predictions(connection,evaluation,RISK_REPORTS)
    measures = []
    for dataset, scope in (("Development","4f368d48-f847-4cd2-a9a7-a828b27f1e25"),
                           ("Holdout","5502124d-8a1b-473d-adcd-fd4619325df9")):
        record = dict(connection.execute(text("""
            WITH scoped AS (SELECT * FROM bi_scope WHERE scope_key=:scope),
            transactions AS (
                SELECT count(*) AS transactions,sum(t.amount) AS total_value,round(avg(t.amount),2) AS average_amount
                FROM bi_transactions t JOIN scoped s USING(dataset_id)
            ), audit AS (
                SELECT count(*) AS exceptions,count(DISTINCT e.transaction_key) AS unique_flagged
                FROM bi_audit_exceptions e JOIN scoped s USING(audit_run_id)
            ), risk AS (
                SELECT count(*) FILTER (WHERE r.review_trigger) AS weighted_reviews,
                       count(*) FILTER (WHERE r.category IN ('high','critical')) AS high_priority,
                       count(*) FILTER (WHERE r.category='medium') AS medium_priority,
                       count(*) FILTER (WHERE r.diagnostic_only) AS diagnostic_only,
                       round(100.0*count(*) FILTER (WHERE r.review_trigger)/nullif(count(*),0),2) AS review_percent
                FROM bi_risk_scores r JOIN scoped s USING(scope_key)
            )
            SELECT * FROM transactions CROSS JOIN audit CROSS JOIN risk
        """),{"scope":scope}).mappings().one())
        measures.append(dict(dataset=dataset,scoring_run_id=scope,**record))
    hourly = [dict(row) for row in connection.execute(text("""
        SELECT simulation_hour,count(*) AS transactions, sum(amount) AS total_value
        FROM bi_transactions t JOIN bi_dataset d USING(dataset_id) WHERE d.dataset='Holdout'
        GROUP BY 1 ORDER BY 1
    """)).mappings()]
    missing = sorted(set(range(49,97))-{r["simulation_hour"] for r in hourly})
    frozen = [dict(r) for r in connection.execute(text("""
        SELECT * FROM bi_evaluation WHERE evaluation_run_id=:id ORDER BY family,metric_key
    """),{"id":str(EVALUATION)}).mappings()]
    timings={}
    for view in TABLES:
        started=perf_counter()
        count=0
        result=connection.execute(text(f"SELECT * FROM {view}").execution_options(yield_per=4000))
        if snapshot:
            with (snapshot/f"{view}.csv").open("w",encoding="utf-8-sig",newline="") as stream:
                writer=csv.writer(stream)
                writer.writerow(result.keys())
                for batch in result.partitions(4000):
                    writer.writerows(batch)
                    count+=len(batch)
        else:
            for batch in result.partitions(4000):
                count+=len(batch)
        timings[view]={"rows":count,"seconds":round(perf_counter()-started,4)}
    role_exists = connection.execute(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='audit_iq_reporting')")).scalar_one()
    role_checks = None
    if role_exists:
        role_checks=dict(connection.execute(text("""
            SELECT bool_and(has_table_privilege('audit_iq_reporting', c.oid, 'SELECT')) AS reads_approved_views,
                   bool_or(has_table_privilege('audit_iq_reporting', c.oid, 'INSERT,UPDATE,DELETE,TRUNCATE')) AS writes_reporting_views,
                   has_table_privilege('audit_iq_reporting', 'public.evaluation_labels', 'SELECT') AS reads_raw_labels
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='public' AND left(c.relname,3)='bi_'
        """)).mappings().one())
    return {"postgresql":connection.execute(text("SHOW server_version")).scalar_one(),"kpis":measures,
            "holdout_hourly":hourly,"holdout_missing_hours":missing,"frozen_evaluation":frozen,
            "prediction_fingerprint":evaluation["prediction_fingerprint"],"reporting_role_exists":role_exists,
            "reporting_role_checks":role_checks,"queries":timings,
            "query_timing_method":"Client elapsed fetch of entire view"+(" including CSV write" if snapshot else "")}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot",type=Path)
    args=parser.parse_args()
    if args.snapshot:
        args.snapshot.mkdir(parents=True,exist_ok=True)
    engine=database_engine()
    try:
        with engine.connect() as connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            result=verify(connection,args.snapshot)
    finally:
        engine.dispose()
    (ROOT/"verification/postgresql.json").write_text(json.dumps(result,indent=2,default=str)+"\n",encoding="utf-8")
    print(f"{len(result['queries'])} views fetched; missing holdout hours: {result['holdout_missing_hours']}; reporting role exists: {result['reporting_role_exists']}")


if __name__=="__main__":
    main()
