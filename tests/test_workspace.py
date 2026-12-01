import csv
import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

if any(importlib.util.find_spec(name) is None for name in ("streamlit", "plotly", "pandas")):
    raise unittest.SkipTest("Install requirements-app.txt to run the Phase 6 tests.")

from openpyxl import Workbook, load_workbook
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from streamlit.testing.v1 import AppTest

from src.database import database_engine, initialize_database
from src.investigations import history, get_case
from src.ui.components import demo_metrics, invalidate
from src.ui.reports import report_rows
from src.workspace import Filters, Scope, catalog, metrics, queue, resolve_scope, transaction_detail
from src.workspace_actions import audit_policy, inspect_upload, uploaded_file, validate_or_load
from src.workspace_exports import files, spreadsheet_value

ROOT = Path(__file__).resolve().parents[1]
MAP = {"transaction_type": "Kind", "amount": "Value", "sender_id": "Origin",
       "receiver_id": "Destination", "source_row_id": "Record", "simulation_hour": "Hour"}
HEADING = "Record,Hour,Kind,Value,Origin,Destination\n"
CSV = (HEADING + "A001,1,WIRE,120,Sender1,ReceiverA\nA002,2,WIRE,10,Sender2,ReceiverA\n"
       "A003,2,WIRE,70,Sender3,ReceiverB\n").encode()


def workbook_bytes():
    book = Workbook()
    sheet = book.active
    sheet.append(tuple(MAP.values()))
    sheet.append(("WIRE", 45, "SenderX", "ReceiverX", "X001", 2))
    memory = io.BytesIO()
    book.save(memory)
    book.close()
    return memory.getvalue()


def element(collection, label):
    return next(widget for widget in collection if widget.label == label)


class WorkspaceUnitTests(unittest.TestCase):
    def test_upload_formats_mapping_and_size(self):
        with uploaded_file("preview.csv", CSV) as path:
            columns, sample, count = inspect_upload(path, MAP)
            self.assertIn("Origin", columns)
            self.assertEqual((sample[0]["Record"], count), ("A001", 3))
            with self.assertRaises(ValueError):
                inspect_upload(path, {"amount": "Value"})
        with uploaded_file("preview.xlsx", workbook_bytes()) as path:
            _, sample, count = inspect_upload(path, MAP)
            self.assertEqual((sample[0]["Record"], count), ("X001", 1))
        with self.assertRaises(ValueError):
            with uploaded_file("pretend.xlsx", CSV):
                pass
        with self.assertRaises(ValueError):
            with uploaded_file("unsafe.csv", b"\x00a,b"):
                pass
        with self.assertRaises(ValueError):
            with uploaded_file("too_large.csv", b"x" * (20 * 1024 ** 2 + 1)):
                pass

    def test_formula_injection_in_both_formats(self):
        record = {"=header": "\ufeff\t=1+1", "case_note": "@SUM(A1:A2)", "ordinary": "Review completed"}
        raw, xlsx = files([record], {"dataset_id": "fixture"})
        output = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
        self.assertTrue(output[0][0].startswith("'="))
        self.assertTrue(output[1][0].startswith("'"))
        self.assertEqual(output[1][1], "'@SUM(A1:A2)")
        self.assertEqual(spreadsheet_value("\x00=1+1"), "'=1+1")
        book = load_workbook(io.BytesIO(xlsx), read_only=True)
        self.addCleanup(book.close)
        self.assertEqual(next(book["Results"].iter_rows(min_row=2))[1].data_type, "s")
        self.assertIn("Provenance", book.sheetnames)

    def test_connectivity_error_is_sanitized(self):
        with patch("src.database.database_engine", side_effect=OperationalError("x", {}, RuntimeError("SECRET"))):
            app = AppTest.from_file(str(ROOT / "app.py")).run(timeout=20)
        self.assertFalse(app.exception)
        self.assertIn("PostgreSQL is unavailable", app.error[0].value)
        self.assertNotIn("SECRET", app.error[0].value)

    def test_cache_invalidation_advances_revision(self):
        app = AppTest.from_string("""
import streamlit as st
from src.ui.components import invalidate
if st.button("Write"):
    invalidate()
st.text(str(st.session_state.get("data_revision", 0)))
""").run()
        self.assertEqual(app.text[0].value, "0")
        app.button[0].click().run()
        self.assertEqual(app.text[0].value, "1")
        self.assertTrue(hasattr(demo_metrics, "clear"))


class WorkspacePostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            admin = database_engine()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))
        cls.addClassCleanup(admin.dispose)
        try:
            with admin.connect() as connection:
                connection.execute(text("SELECT 1"))
        except OperationalError:
            raise unittest.SkipTest("Configured PostgreSQL server could not be reached.")
        schema = f"audit_phase6_test_{uuid4().hex}"
        with admin.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def drop_schema():
            with admin.begin() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        cls.addClassCleanup(drop_schema)
        cls.engine = database_engine()

        @event.listens_for(cls.engine, "connect")
        def select_schema(connection, _):
            with connection.cursor() as cursor:
                cursor.execute(f"SET search_path TO {schema}")
            connection.commit()

        cls.addClassCleanup(cls.engine.dispose)
        initialize_database(cls.engine)
        cls.csv = validate_or_load("controlled.csv", CSV, MAP, engine=cls.engine)
        cls.xlsx = validate_or_load("controlled.xlsx", workbook_bytes(), MAP, engine=cls.engine)

    def page(self, module, dataset=None):
        app = AppTest.from_string(f"from app import show\nfrom src.ui.{module} import render\nshow(render)")
        if dataset:
            app.session_state["next_dataset"] = str(dataset)
        return app.run(timeout=30)

    def test_end_to_end_streamlit_audit_score_case_reload_and_export(self):
        import app as application

        with patch.object(application, "database_engine", return_value=self.engine):
            app = self.page("audit_configuration", self.csv["dataset_id"])
            self.assertFalse(app.exception)
            self.assertFalse(app.error, app.error)
            element(app.checkbox, "R02 · High-value transactions").set_value(True)
            element(app.checkbox, "R04 · Unusual transaction amounts").set_value(True)
            element(app.text_area, "R02 fixed threshold overrides").set_value("WIRE=100")
            element(app.text_area, "R04 fixed threshold overrides").set_value("WIRE=100")
            element(app.button, "Run audit").click().run(timeout=40)
            self.assertFalse(app.error, app.error)
            audit_id = app.session_state["context_audit"]
            self.assertTrue(audit_id)
            element(app.button, "Calculate risk scores").click().run(timeout=40)
            self.assertFalse(app.error, app.error)
            score_id = app.session_state["context_score"]
            self.assertTrue(score_id)
            scope = Scope(self.csv["dataset_id"], audit_id, score_id)
            with self.engine.connect() as connection:
                scoped = resolve_scope(connection, scope.dataset_id, scope.audit_id, scope.scoring_id)
                values = metrics(connection, scoped)
                self.assertEqual((values["transactions"], values["review_triggers"], values["high_priority"]), (3, 1, 1))
                first = queue(connection, scoped, limit=1)
                second = queue(connection, scoped, page=1, limit=1)
                self.assertNotEqual(first[0]["source_row_id"], second[0]["source_row_id"])
                self.assertEqual(first[0]["matched"], 3)
                self.assertEqual(queue(connection, scoped, Filters(sender="unknown")), [])
                self.assertEqual(len(transaction_detail(connection, scoped, "A001")["findings"]), 2)
                self.assertEqual(report_rows(connection, scoped, Filters(transaction="A001"), "Audit exception details")[0]["source_row_id"], "A001")
                with self.assertRaises(ValueError):
                    resolve_scope(connection, self.xlsx["dataset_id"], scoped.audit_id, scoped.scoring_id)
            investigation = self.page("investigation", self.csv["dataset_id"])
            self.assertFalse(investigation.error, investigation.error)
            self.assertEqual(element(investigation.selectbox, "Inspect source row").value, "A001")
            element(investigation.text_input, "Reviewer display name").set_value("QA reviewer")
            element(investigation.text_area, "Initial note").set_value("Controlled verification")
            element(investigation.button, "Create case").click().run(timeout=30)
            self.assertFalse(investigation.error, investigation.error)
            element(investigation.selectbox, "Status").set_value("Under review")
            element(investigation.text_area, "Add a note").set_value("=1+1")
            element(investigation.button, "Save case update").click().run(timeout=30)
            self.assertFalse(investigation.error, investigation.error)
            reloaded = self.page("investigation", self.csv["dataset_id"])
            self.assertEqual(element(reloaded.selectbox, "Status").value, "Under review")
            with self.engine.connect() as connection:
                case = get_case(connection, scope, "A001")
                self.assertEqual(case["version"], 2)
                events = history(connection, scope, case["case_id"])
                self.assertEqual(len(events), 4)
                self.assertEqual(events[0]["note"], "=1+1")
            with self.engine.begin() as connection, self.assertRaises(SQLAlchemyError):
                with connection.begin_nested():
                    connection.execute(text("DELETE FROM investigation_events WHERE case_id = :id"), {"id": case["case_id"]})
            exports = self.page("reports", self.csv["dataset_id"])
            element(exports.selectbox, "Report").set_value("Investigation event history").run(timeout=30)
            element(exports.text_input, "Source row ID").set_value("A001")
            element(exports.button, "Prepare report").click().run(timeout=30)
            self.assertFalse(exports.error, exports.error)
            _, csv_data, xlsx_data, _, _, count = exports.session_state["prepared_report"]
            self.assertEqual(count, 4)
            self.assertIn("'=1+1", csv_data.decode("utf-8-sig"))
            self.assertTrue(xlsx_data.startswith(b"PK"))
            self.assertNotIn("is_fraud", csv_data.decode("utf-8-sig"))

    def test_ingestion_reconciliation_and_invalid_configuration(self):
        self.assertEqual((self.csv["inserted_rows"], self.xlsx["inserted_rows"]), (3, 1))
        retry = validate_or_load("controlled.csv", CSV, MAP, engine=self.engine)
        self.assertEqual((retry["status"], retry["inserted_rows"]), ("skipped", 0))
        with self.engine.connect() as connection:
            self.assertEqual(len(catalog(connection)), 2)
            with self.assertRaises(ValueError):
                audit_policy(connection, self.csv["dataset_id"], None, {"R02": {"fixed_thresholds": {"WIRE": "-1"}}})
            with self.assertRaisesRegex(ValueError, "PaySim"):
                audit_policy(connection, self.csv["dataset_id"], uuid4(), {"R02": {"enabled": True}})
        bad = validate_or_load("controlled_bad.csv", HEADING.encode() + b"A004,2,WIRE,abc,S,R\n", MAP)
        self.assertEqual((bad["valid_rows"], bad["rejected_rows"]), (0, 1))
        import app as application

        with patch.object(application, "database_engine", return_value=self.engine):
            rendered = self.page("data_management")
            element(rendered.radio, "Data workflow").set_value("Upload a file").run(timeout=30)
            self.assertFalse(rendered.error, rendered.error)
            self.assertEqual(len(rendered.get("file_uploader")), 1)

    def test_empty_overview_and_dataset_selection(self):
        with patch("src.database.database_engine", return_value=self.engine):
            rendered = AppTest.from_file(str(ROOT / "app.py")).run(timeout=30)
            self.assertFalse(rendered.exception)
            self.assertFalse(rendered.error, rendered.error)
            self.assertEqual(element(rendered.metric, "Transactions").value, "1")
            rendered.selectbox(key="context_dataset").set_value(str(UUID(self.csv["dataset_id"]))).run(timeout=30)
            self.assertEqual(element(rendered.metric, "Transactions").value, "3")
            category = element(rendered.multiselect, "Risk category")
            if not category.disabled:
                category.set_value(["critical"]).run(timeout=30)
                self.assertEqual(element(rendered.metric, "Transactions").value, "0")
        with self.engine.connect() as connection:
            self.assertEqual(metrics(connection, Scope(uuid4()))["transactions"], 0)
