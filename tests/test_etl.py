import csv
from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook
from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError, OperationalError

from src.database import database_engine, initialize_database
from src.etl import run_pipeline

ROOT = Path(__file__).resolve().parent
HEADER = ["source_row_id", "transaction_type", "amount", "sender_id", "receiver_id"]
ONE = ["001", "PAYMENT", "10.20", "0009", "M2"]
MAPPING = dict(zip(HEADER, HEADER, strict=True))


class Fixtures:
    def setUp(self):
        directory = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def csv(self, filename, *rows):
        path = self.directory / filename
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(rows)
        return path

    def run_etl(self, source, **kwargs):
        return run_pipeline(source, reports=self.directory, batch_size=2, **kwargs)


class ValidationTests(Fixtures, unittest.TestCase):
    def test_valid_minimum_input(self):
        source = self.csv("minimum.csv", HEADER[1:], ONE[1:])
        report = self.run_etl(source)
        self.assertEqual((report["status"], report["valid_rows"]), ("validated", 1))

    def test_missing_required_column(self):
        source = self.csv("missing.csv", HEADER[:-1], ONE[:-1])
        report = self.run_etl(source, mapping=MAPPING)
        self.assertEqual(report["status"], "failed")
        self.assertIn("receiver_id", report["error"])

    def test_invalid_and_nonfinite_numeric(self):
        source = self.csv("invalid.csv", HEADER, ONE, ["002", "PAYMENT", "nine", "A", "B"],
                          ["003", "PAYMENT", "NaN", "A", "B"])
        report = self.run_etl(source, mapping=MAPPING)
        self.assertEqual(report["rejected_rows"], 2)
        self.assertEqual(report["issue_counts"], {
            "amount: invalid_numeric": 1, "amount: non_finite_numeric": 1,
        })

    def test_empty_account_and_negative_amount(self):
        source = self.csv("invalid.csv", HEADER, ["001", "PAYMENT", "-3", " ", "M2"])
        report = self.run_etl(source, mapping=MAPPING)
        self.assertEqual(report["rejected_rows"], 1)
        self.assertEqual(report["issue_counts"], {
            "amount: negative_amount": 1, "sender_id: missing_required_value": 1,
        })

    def test_preserves_suspicious_valid_transactions(self):
        fields = HEADER + ["sender_opening_balance", "sender_closing_balance"]
        source = self.csv("valid.csv", fields, ["001", "TRANSFER", "999999999", "A", "B", "0", "-10"],
                          ["002", "TRANSFER", "999999999", "A", "B", "0", "-10"])
        report = self.run_etl(source, mapping=dict(zip(fields, fields, strict=True)))
        self.assertEqual((report["valid_rows"], report["rejected_rows"], report["duplicate_rows"]), (2, 0, 0))

    def test_counts_reconcile_and_issues_are_quarantined(self):
        source = self.csv("mixed.csv", HEADER, ONE, ONE,
                          ["002", "PAYMENT", "3.00", "A"], ["003", "WIRE", "9", "A", "B"])
        report = self.run_etl(source, mapping=MAPPING, allowed_types=["PAYMENT"])
        self.assertEqual((report["input_rows"], report["valid_rows"], report["rejected_rows"],
                          report["duplicate_rows"], report["inserted_rows"], report["skipped_rows"]),
                         (4, 1, 2, 1, 0, 1))
        quarantine = (self.directory / report["run_id"] / "quarantine.jsonl").read_text(encoding="utf-8")
        self.assertIn("malformed_record", quarantine)
        self.assertIn("exact_duplicate_record", quarantine)
        self.assertIn("unsupported_transaction_type", quarantine)

    def test_malformed_quote_is_quarantined_and_aborts(self):
        source = self.csv("syntax.csv", HEADER, ONE)
        with source.open("a", encoding="utf-8") as stream:
            stream.write('002,PAYMENT,10,"unfinished\n')
        report = self.run_etl(source, mapping=MAPPING)
        self.assertEqual((report["status"], report["input_rows"], report["rejected_rows"]), ("failed", 2, 1))
        self.assertEqual(report["issue_counts"], {"_record: malformed_csv_syntax": 1})

    def test_evaluation_separation_and_rejected_linkage(self):
        source = self.csv("valid.csv", HEADER, ONE, ["002", "WIRE", "-9", "A", "B"])
        label = self.csv("labels.csv", ["source_row_id", "isFraud", "isFlaggedFraud"],
                         ["001", "0", "0"], ["002", "1", "0"])
        report = self.run_etl(source, mapping=MAPPING, labels=label)
        self.assertEqual((report["status"], report["evaluation_quarantined_rows"],
                          report["fraud_prevalence"]), ("validated", 1, 0.5))
        embedded = self.csv("embedded.csv", HEADER + ["isFraud"], ONE + ["1"])
        self.assertIn("separate evaluation", self.run_etl(embedded, mapping=MAPPING)["error"])

    def test_xlsx_upload_and_invalid_simulation_hour(self):
        workbook = Workbook()
        sheet = workbook.active
        fields = HEADER + ["simulation_hour"]
        sheet.append(fields)
        sheet.append(ONE + [1])
        sheet.append(["002", "PAYMENT", "12.50", "B", "C", "1.5"])
        sheet.append(["003", "PAYMENT", "=SUM(1,2)", "B", "C", 1])
        source = self.directory / "upload.xlsx"
        workbook.save(source)
        workbook.close()
        report = self.run_etl(source, mapping=dict(zip(fields, fields, strict=True)))
        self.assertEqual((report["valid_rows"], report["rejected_rows"]), (1, 2))
        self.assertEqual(report["issue_counts"], {
            "simulation_hour: invalid_simulation_hour": 1, "amount: invalid_text_or_formula": 1,
        })


class PostgresTests(Fixtures, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from uuid import uuid4

        try:
            engine = database_engine()
        except ValueError as exc:
            raise unittest.SkipTest(str(exc))
        cls.addClassCleanup(engine.dispose)
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except OperationalError:
            raise unittest.SkipTest("Configured PostgreSQL server could not be reached.")
        schema = f"audit_iq_test_{uuid4().hex}"
        with engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def drop_schema():
            with engine.begin() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        cls.addClassCleanup(drop_schema)
        cls.engine = database_engine()

        @event.listens_for(cls.engine, "connect")
        def use_test_schema(connection, _record):
            with connection.cursor() as cursor:
                cursor.execute(f"SET search_path TO {schema}")
            connection.commit()

        cls.addClassCleanup(cls.engine.dispose)
        initialize_database(cls.engine)
        initialize_database(cls.engine)

    def test_duplicate_ingestion_and_view_isolation(self):
        source = self.csv("repeat.csv", HEADER, ONE)
        labels = self.csv("labels.csv", ["source_row_id", "isFraud", "isFlaggedFraud"], ["001", "1", "0"])
        first = self.run_etl(source, mapping=MAPPING, engine=self.engine, labels=labels)
        second = self.run_etl(source, mapping=MAPPING, engine=self.engine, labels=labels)
        self.assertEqual((first["status"], first["inserted_rows"]), ("loaded", 1), first)
        self.assertEqual((second["status"], second["inserted_rows"], second["skipped_rows"]),
                         ("skipped", 0, 1), second)
        self.assertEqual(second["evaluation_rows"], 1)
        with self.engine.connect() as connection:
            query = text("SELECT * FROM clean_transactions WHERE dataset_id = :dataset")
            row = connection.execute(query, {"dataset": first["dataset_id"]}).mappings().one()
            self.assertEqual((row["source_row_id"], row["sender_id"]), ("001", "0009"))
            self.assertNotIn("is_fraud", row)
            self.assertNotIn("is_flagged_fraud", row)

    def test_transaction_rollback_and_retry(self):
        source = self.csv("rollback.csv", HEADER, ["017", "PAYMENT", "19", "A", "B"])
        labels = self.csv("labels.csv", ["source_row_id", "isFraud", "isFlaggedFraud"], ["018", "0", "0"])
        report = self.run_etl(source, mapping=MAPPING, engine=self.engine, labels=labels)
        self.assertEqual((report["status"], report["inserted_rows"]), ("failed", 0))
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text(
                "SELECT count(*) FROM transactions WHERE dataset_id = :dataset"
            ), {"dataset": report["dataset_id"]}).scalar_one(), 0)
            self.assertEqual(connection.execute(text(
                "SELECT status FROM etl_runs WHERE run_id = :run"
            ), {"run": report["run_id"]}).scalar_one(), "failed")
        labels = self.csv("labels.csv", ["source_row_id", "isFraud", "isFlaggedFraud"], ["017", "0", "0"])
        retry = self.run_etl(source, mapping=MAPPING, engine=self.engine, labels=labels)
        self.assertEqual((retry["status"], retry["inserted_rows"]), ("loaded", 1), retry)

    def test_constraints_and_quarantined_label_fk(self):
        source = self.csv("constraints.csv", HEADER, ["027", "PAYMENT", "33", "A", "B"],
                          ["028", "PAYMENT", "-1", "A", "B"])
        labels = self.csv("labels.csv", ["source_row_id", "isFraud", "isFlaggedFraud"],
                          ["027", "0", "0"], ["028", "1", "0"])
        report = self.run_etl(source, mapping=MAPPING, engine=self.engine, labels=labels)
        self.assertEqual((report["status"], report["evaluation_quarantined_rows"]), ("loaded", 1), report)
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.execute(text(
                "UPDATE transactions SET amount = 'NaN' WHERE dataset_id = :dataset"
            ), {"dataset": report["dataset_id"]})
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.execute(text(
                "UPDATE evaluation_labels SET quarantine_issue_id = gen_random_uuid() "
                "WHERE dataset_id = :dataset AND quarantine_issue_id IS NOT NULL"
            ), {"dataset": report["dataset_id"]})
