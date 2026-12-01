"""Phase 7 reporting contracts against the existing, unchanged PaySim database."""
import json
from pathlib import Path
import unittest

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.database import database_engine

ROOT = Path(__file__).resolve().parents[1] / "dashboards/powerbi"
DEV = "4f368d48-f847-4cd2-a9a7-a828b27f1e25"
HOLDOUT = "5502124d-8a1b-473d-adcd-fd4619325df9"


class PowerBISourceTests(unittest.TestCase):
    def test_investigation_and_monitoring_color_bindings(self):
        project = ROOT / "report"
        model = (project / "AuditIQ.SemanticModel/definition/tables/DimDataset.tmdl").read_text(encoding="utf-8")
        measures = {
            "Risk Cell Color", "Risk Cell Text Color", "Risk Chart Color", "Case Status Color",
        }
        for name in measures:
            self.assertEqual(model.count(f"measure '{name}' ="), 1)
        expected = {
            "Transaction investigation queue": {
                "FactRiskScores.final_score": "Risk Cell Color",
                "DimRiskCategory.risk_category": "Risk Cell Color",
                "FactRiskScores.investigation_status": "Case Status Color",
            },
            "Recorded balances and score evidence": {"FactRiskScores.final_score": "Risk Cell Color"},
            "Investigation status and event history": {"FactInvestigations.investigation_status": "Case Status Color"},
        }
        found = {}
        chart_measure = None
        for path in project.glob("*.Report/definition/pages/*/visuals/*/visual.json"):
            visual = json.loads(path.read_text(encoding="utf-8"))["visual"]
            title = visual.get("visualContainerObjects", {}).get("title")
            if not title:
                continue
            label = title[0]["properties"]["text"]["expr"]["Literal"]["Value"].strip("'")
            if label in expected:
                found[label] = {
                    entry["selector"]["metadata"]: entry["properties"]["backColor"]["solid"]["color"]["expr"]["Measure"]["Property"]
                    for entry in visual["objects"]["values"]
                }
            if label == "Risk category" and visual["visualType"] == "columnChart":
                chart = visual["objects"]["dataPoint"][0]
                chart_measure = chart["properties"]["fill"]["solid"]["color"]["expr"]["Measure"]["Property"]
        self.assertEqual(found, expected)
        self.assertEqual(chart_measure, "Risk Chart Color")

    def test_model_relationships_and_visual_references(self):
        project=ROOT/"report"
        binding=json.loads((project/"AuditIQ.Report/definition.pbir").read_text(encoding="utf-8"))
        self.assertTrue(binding["$schema"].endswith("/definitionProperties/1.0.0/schema.json"))
        self.assertEqual(binding["version"],"4.0")
        self.assertEqual(binding["datasetReference"],{"byPath":{"path":"../AuditIQ.SemanticModel"}})
        pages=list(project.glob("*.Report/definition/pages/*/page.json"))
        self.assertEqual(len(pages),3)
        table_files=list(project.glob("*.SemanticModel/definition/tables/*.tmdl"))
        fields={p.stem:p.read_text(encoding="utf-8") for p in table_files}
        self.assertEqual(len(fields),16)
        rels=json.loads((ROOT/"model/relationships.json").read_text())
        self.assertEqual(len({r["many"] for r in rels}),len(rels))
        for relation in rels:
            self.assertEqual(relation["filter"],"one-to-many")
            for side in ("one","many"):
                table,col=relation[side].split(".")
                self.assertIn(f"column {col}\n",fields[table])
        for visual in project.glob("*.Report/definition/pages/*/visuals/*/visual.json"):
            payload=json.loads(visual.read_text())
            for query in payload["visual"].get("query",{}).get("queryState",{}).values():
                for projection in query["projections"]:
                    kind, expr=next(iter(projection["field"].items()))
                    entity=expr["Expression"]["SourceRef"]["Entity"]
                    name=expr["Property"]
                    declaration=f"measure '{name}'" if kind=="Measure" else f"column {name}\n"
                    self.assertIn(declaration,fields[entity],visual.name)


class PowerBIPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            engine=database_engine()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))
        cls.addClassCleanup(engine.dispose)
        try:
            cls.db=engine.connect()
        except OperationalError:
            raise unittest.SkipTest("Audit IQ PostgreSQL unavailable.")
        cls.addClassCleanup(cls.db.close)
        if cls.db.execute(text("SELECT current_database()")).scalar_one() != "audit_iq":
            raise unittest.SkipTest("The Power BI baseline is scoped to the audit_iq database.")

    def test_transaction_grain_and_cross_dataset_isolation(self):
        result=self.db.execute(text("""
            SELECT d.dataset,count(t.transaction_key),count(DISTINCT t.transaction_key),sum(t.amount)
            FROM bi_dataset d LEFT JOIN bi_transactions t USING(dataset_id) GROUP BY 1 ORDER BY 1
        """)).all()
        self.assertEqual([(row[0],row[1],row[2]) for row in result],[
            ("Calibration",0,0),("Development",108717,108717),("Holdout",29310,29310)])
        self.assertEqual(str(result[1][3]),"19102540693.86")
        self.assertEqual(str(result[2][3]),"4277631833.22")

    def test_run_isolation_control_and_exception_reconciliation(self):
        facts=self.db.execute(text("""
            SELECT s.scope_key,count(e.finding_key),count(DISTINCT e.transaction_key),
                   count(*) FILTER (WHERE e.dataset_id<>s.dataset_id)
            FROM bi_scope s JOIN bi_audit_exceptions e USING(audit_run_id)
            WHERE s.scope_key IN (:dev,:holdout) GROUP BY 1 ORDER BY 1
        """),{"dev":DEV,"holdout":HOLDOUT}).all()
        self.assertEqual([tuple(row) for row in facts],[(DEV,67121,57225,0),(HOLDOUT,15135,14201,0)])
        disabled=self.db.execute(text("""
           SELECT c.execution_status,c.evaluated,c.flagged
           FROM bi_control_execution c JOIN bi_scope s USING (audit_run_id)
           WHERE s.scope_key=:id AND c.control_key LIKE 'R05:%'
        """),{"id":HOLDOUT}).one()
        self.assertEqual(tuple(disabled),("disabled",0,0))

    def test_risk_counts_and_investigation_joins(self):
        scoped=self.db.execute(text("""
            SELECT scope_key,count(*),count(DISTINCT transaction_key),
                   count(*) FILTER (WHERE review_trigger),
                   count(*) FILTER (WHERE category='high'),
                   count(*) FILTER (WHERE diagnostic_only)
            FROM bi_risk_scores WHERE scope_key IN (:dev,:holdout) GROUP BY 1 ORDER BY 1
        """),{"dev":DEV,"holdout":HOLDOUT}).all()
        self.assertEqual([tuple(row) for row in scoped],[(DEV,108717,108717,2311,1349,54914),
                                                         (HOLDOUT,29310,29310,647,452,13554)])
        orphan=self.db.execute(text("""
            SELECT count(*) FROM bi_investigation_events e
            LEFT JOIN bi_investigations i USING (case_id) WHERE i.case_id IS NULL
        """)).scalar_one()
        self.assertEqual(orphan,0)

    def test_frozen_metrics_and_no_raw_label_columns(self):
        expected="3c35aa33bc84fd101aac27ef437552b43569d8e547f9825b80e436d520936639"
        row=self.db.execute(text("""
            SELECT tp,fp,tn,fn,prediction_fingerprint FROM bi_evaluation
            WHERE family='strategy' AND metric_key='D_score_ge_40'
        """)).one()
        self.assertEqual(tuple(row),(181,271,28467,391,expected))
        columns=self.db.execute(text("""
            SELECT count(*) FROM information_schema.columns
            WHERE table_schema='public' AND left(table_name,3)='bi_' AND column_name IN ('is_fraud','is_flagged_fraud')
        """)).scalar_one()
        self.assertEqual(columns,0)

    def test_reporting_role_permissions_when_provisioned(self):
        exists=self.db.execute(text("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='audit_iq_reporting')")).scalar_one()
        if not exists:
            self.skipTest("Run the interactive administrator setup for audit_iq_reporting.")
        row=self.db.execute(text("""
            SELECT has_table_privilege('audit_iq_reporting','public.bi_transactions','SELECT'),
                   has_table_privilege('audit_iq_reporting','public.transactions','SELECT'),
                   has_table_privilege('audit_iq_reporting','public.transactions','INSERT,UPDATE,DELETE'),
                   has_table_privilege('audit_iq_reporting','public.evaluation_labels','SELECT')
        """)).one()
        self.assertEqual(tuple(row),(True,False,False,False))
