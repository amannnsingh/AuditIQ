import csv
from decimal import Decimal
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError

from src.audit import run_audit, write_findings
from src.audit_calibration import CALIBRATE
from src.audit_rules import RULES, configure
from src.database import database_engine, initialize_database
from src.etl import run_pipeline


D = Decimal
CONTEXT = {"thresholds": {}, "minimum_sample": 1000, "source_kind": "paysim", "profile_id": None}
ROOT = Path(__file__).resolve().parent


def transaction(row_id, kind="TRANSFER", amount="10", hour=1, sender="C1", receiver="C2", **balances):
    return dict(source_row_id=str(row_id), transaction_type=kind, amount=D(amount),
                simulation_hour=hour, sender_id=sender, receiver_id=receiver, currency=None,
                **{key: D(value) for key, value in balances.items()})


def evaluate(rule, rows, context=CONTEXT, **parameters):
    return RULES[rule].execute(rows, configure([rule], {rule: parameters})[rule], context)


class AuditRuleTests(unittest.TestCase):
    def test_duplicate_groups_flag_all_members_and_are_deterministic(self):
        rows = [transaction(1), transaction(2), transaction(3, hour=2), transaction(4, hour=None)]
        first = evaluate("R01", rows)
        second = evaluate("R01", list(reversed(rows)))
        self.assertEqual(first.flagged, {"1", "2"})
        by_id = lambda result: {item.source_row_id: item.evidence for item in result.findings}
        self.assertEqual(by_id(first), by_id(second))
        self.assertEqual(first.findings[0].evidence["related_source_row_ids"], ["1", "2"])
        self.assertEqual(first.record_status("3"), "passed")
        self.assertEqual(first.record_status("4"), "not_applicable")

    def test_high_value_boundary_override_and_unknown_type(self):
        sample = {"sample_count": 1000, "p99": D("10")}
        context = dict(CONTEXT, thresholds={"TRANSFER": sample}, profile_id="example")
        rows = [transaction(1), transaction(2, amount="10.01"), transaction(3, kind="UNKNOWN")]
        result = evaluate("R02", rows, context)
        self.assertEqual(result.flagged, {"2"})
        self.assertEqual(result.record_status("3"), "not_applicable")
        self.assertEqual(result.details["not_applicable_reasons"], {"unknown_type": 1})
        self.assertEqual(result.findings[0].evidence["absolute_excess"], D(".01"))
        self.assertEqual(evaluate("R02", rows, context, fixed_thresholds={"TRANSFER": 9}).flagged, {"1", "2"})

    def test_unusual_amount_zero_iqr_small_groups_and_multiplier(self):
        sample = {"sample_count": 1000, "q1": D(1), "q3": D(4), "iqr": D(3)}
        context = dict(CONTEXT, thresholds={
            "TRANSFER": sample, "DEBIT": dict(sample, sample_count=20), "PAYMENT": dict(sample, iqr=D(0)),
        })
        rows = [transaction(1), transaction(2, amount="10.01"), transaction(3, kind="DEBIT"),
                transaction(4, kind="PAYMENT"), transaction(5, kind="UNKNOWN")]
        outcome = evaluate("R04", rows, context)
        self.assertEqual(outcome.flagged, {"2"})
        self.assertEqual(outcome.not_applicable, 3)
        self.assertEqual(evaluate("R04", rows, context, multiplier="1").flagged, {"1", "2"})
        self.assertEqual(evaluate("R04", rows).status, "not_applicable")

    def test_reconciliation_legs_tolerance_and_merchant_exclusion(self):
        balance = dict(sender_opening_balance="20", sender_closing_balance="9.99",
                       receiver_opening_balance="5", receiver_closing_balance="15.02")
        rows = [transaction(1, **balance), transaction(2, receiver="M2", **balance),
                transaction(3, **dict(balance, sender_closing_balance="9.98"))]
        outcome = evaluate("R03", rows)
        self.assertEqual(outcome.flagged, {"1", "3"})
        self.assertEqual(len(outcome.findings), 3)
        self.assertEqual({item.finding_key for item in outcome.findings if item.source_row_id == "3"},
                         {"sender", "receiver"})
        self.assertEqual({item.classification for item in outcome.findings}, {"diagnostic"})
        self.assertEqual(evaluate("R03", rows, dict(CONTEXT, source_kind="upload")).status, "not_applicable")

    def test_rolling_hour_bounds_aggregate_boundary_and_disabled(self):
        rows = [
            transaction(1, kind="PAYMENT", hour=1, amount="100"),
            transaction(2, kind="PAYMENT", hour=2, amount="5"),
            transaction(3, kind="PAYMENT", hour=2, amount="1"),
            transaction(4, kind="PAYMENT", hour=3, amount="6"),
            transaction(5, kind="PAYMENT", hour=3, amount="6"),
        ]
        params = dict(enabled=True, minimum_count=2, window_hours=2, individual_threshold=5)
        self.assertEqual(evaluate("R05", rows).record_status("1"), "disabled")
        outcome = evaluate("R05", rows, **params, aggregate_threshold=16)
        self.assertEqual(outcome.flagged, {"2", "4", "5"})
        self.assertEqual(outcome.record_status("1"), "not_applicable")
        self.assertEqual(outcome.record_status("3"), "not_applicable")
        edge = next(item for item in outcome.findings if item.source_row_id == "4")
        self.assertEqual(edge.evidence["contributing_source_row_ids"], ["2", "4", "5"])
        self.assertEqual(edge.evidence["first_hour_inclusive"], 2)
        self.assertEqual(evaluate("R05", rows, **params, aggregate_threshold=17).flagged, {"2"})
        self.assertEqual(evaluate("R05", rows[3:], **params, aggregate_threshold=1).status, "not_applicable")

    def test_missing_features_and_labels_cannot_enter_configuration(self):
        self.assertEqual(evaluate("R02", [{"source_row_id": "1"}]).record_status("1"), "not_applicable")
        with self.assertRaises(ValueError):
            configure(["R01"], {"R01": {"match_fields": ["amount", "is_fraud"]}})


class PostgresAuditTests(unittest.TestCase):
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
        schema = f"audit_phase4_test_{uuid4().hex}"
        with admin.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def drop_schema():
            with admin.begin() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        cls.addClassCleanup(drop_schema)
        cls.engine = database_engine()

        @event.listens_for(cls.engine, "connect")
        def use_test_schema(connection, _):
            with connection.cursor() as cursor:
                cursor.execute(f"SET search_path TO {schema}")
            connection.commit()

        cls.addClassCleanup(cls.engine.dispose)
        initialize_database(cls.engine)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.reports = Path(temp.name)
        source = self.reports / "fixture.csv"
        with source.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows([
                ["source_row_id", "step", "type", "amount", "nameOrig", "nameDest",
                 "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"],
                ["1", "1", "TRANSFER", "10", "C1", "C2", "100", "80", "10", "30"],
            ])
        self.dataset_id = run_pipeline(source, paysim=True, features_only=True, engine=self.engine,
                                       reports=self.reports)["dataset_id"]

    def test_persist_results_labels_isolated_and_configuration_immutable(self):
        overrides = {key: {"fixed_thresholds": {"TRANSFER": "9"}} for key in ("R02", "R04")}
        with self.engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE evaluation_labels RENAME TO unavailable_labels")
        try:
            result = run_audit(self.engine, self.dataset_id, None, ["R02", "R03", "R04", "R05"], overrides, self.reports)
        finally:
            with self.engine.begin() as connection:
                connection.exec_driver_sql("ALTER TABLE unavailable_labels RENAME TO evaluation_labels")
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual((result["unique_flagged"], result["total_exceptions"]), (1, 4))
        self.assertEqual(result["exception_classes"], {"diagnostic": 2, "review": 2})
        self.assertEqual(result["configuration_snapshot"]["rules"]["R02"]["parameters"]["fixed_thresholds"],
                         {"TRANSFER": "9"})
        self.assertEqual(result["controls"][-1]["applicability_status"], "disabled")
        with self.assertRaises(SQLAlchemyError), self.engine.begin() as connection:
            connection.execute(text("UPDATE audit_runs SET configuration_snapshot = '{}' WHERE run_id = :id"),
                               {"id": result["run_id"]})

    def test_rollback_removes_all_partial_findings(self):
        def fail_after_insert(connection, findings, parameters):
            write_findings(connection, findings, parameters)
            raise RuntimeError("Controlled rollback fixture")

        with patch("src.audit.write_findings", side_effect=fail_after_insert):
            result = run_audit(self.engine, self.dataset_id, None, ["R03"], {}, self.reports)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["total_exceptions"], 0)
        self.assertEqual(result["controls"][0]["applicability_status"], "error")
        with self.engine.connect() as connection:
            rows = connection.execute(text("SELECT count(*) FROM audit_exceptions WHERE run_id = :id"),
                                      {"id": result["run_id"]}).scalar_one()
        self.assertEqual(rows, 0)

    def test_database_blocks_duplicate_exception_and_calibration_is_numeric(self):
        with self.engine.connect() as connection:
            row = connection.execute(CALIBRATE, {"dataset_id": self.dataset_id}).mappings().one()
        self.assertEqual((row["sample_count"], row["q1"], row["p99"]), (1, D(10), D(10)))
        result = run_audit(self.engine, self.dataset_id, None, ["R03"], {}, self.reports)
        self.assertEqual(result["status"], "completed")
        with self.assertRaises(IntegrityError), self.engine.begin() as connection:
            connection.execute(text("INSERT INTO audit_exceptions SELECT * FROM audit_exceptions WHERE run_id = :id"),
                               {"id": result["run_id"]})

    def test_frozen_profile_computation_is_immutable(self):
        source = self.reports / "other.csv"
        source.write_text("transaction_type,amount,sender_id,receiver_id\nPAYMENT,11,A,B\n", encoding="utf-8")
        other = run_pipeline(source, engine=self.engine, reports=self.reports)["dataset_id"]
        profile_id = uuid4()
        params = {"profile": profile_id, "dataset": self.dataset_id, "other": other}
        with self.engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO calibration_profiles
                (profile_id, dataset_id, development_dataset_id, raw_sha256, start_hour, end_hour, rows,
                 method, configuration_version, options)
                VALUES (:profile, :dataset, :other, repeat('0', 64), 1, 1, 1, 'fixture', 'fixture', '{}')
            """), params)
            connection.execute(text("""
                INSERT INTO calibration_thresholds (profile_id, transaction_type, sample_count)
                VALUES (:profile, 'PAYMENT', 1)
            """), params)
            connection.execute(text("""
                UPDATE calibration_profiles SET frozen_at = clock_timestamp() WHERE profile_id = :profile
            """), params)
        with self.assertRaises(SQLAlchemyError), self.engine.begin() as connection:
            connection.execute(text("""
                UPDATE calibration_thresholds SET sample_count = 2 WHERE profile_id = :profile
            """), params)
