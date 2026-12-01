from decimal import Decimal
from hashlib import file_digest
from importlib.util import find_spec
import unittest

if any(find_spec(package) is None for package in ("pandas", "numpy", "scipy", "matplotlib", "seaborn")):
    raise unittest.SkipTest("Install requirements-eda.txt to run the Phase 3 tests.")

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from src.database import database_engine
from src.eda import (
    WORKING, balance_reconciliation, describe, group_summary, read_sql_blocks,
    threshold_research, verify_sql,
)


class EDATests(unittest.TestCase):
    def test_descriptive_statistics_and_linear_percentiles(self):
        result = describe([1, 2, 3, 4, 5])
        self.assertEqual(result["count"], 5)
        self.assertEqual(result["mean"], 3)
        self.assertEqual(result["median"], 3)
        self.assertEqual(result["q1"], 2)
        self.assertEqual(result["q3"], 4)
        self.assertEqual(result["iqr"], 2)
        self.assertAlmostEqual(result["p99"], 4.96)
        self.assertAlmostEqual(result["stddev"], 2.5 ** .5)

    def test_threshold_fences_inactive_groups_and_strict_exceedance(self):
        frame = pd.DataFrame({
            "transaction_type": ["A"] * 5 + ["B"] * 4 + ["C"],
            "amount": [1, 2, 3, 4, 100, 1, 1, 1, 1, 500],
        })
        thresholds = threshold_research(frame, minimum_group=4).set_index(["transaction_type", "method"])
        self.assertEqual(thresholds.loc[("A", "IQR 1.5"), "threshold"], 7)
        self.assertEqual(thresholds.loc[("A", "IQR 1.5"), "exceeds"], 1)
        self.assertEqual(thresholds.loc[("B", "IQR 3.0"), "status"], "zero_iqr")
        self.assertEqual(thresholds.loc[("B", "P99"), "exceeds"], 0)
        self.assertEqual(thresholds.loc[("C", "P95"), "status"], "insufficient_group")

    def test_threshold_research_rejects_label_columns(self):
        frame = pd.DataFrame({"transaction_type": ["A"], "amount": [1], "is_fraud": [True]})
        with self.assertRaisesRegex(ValueError, "amount only"):
            threshold_research(frame, minimum_group=1)

    def test_grouped_transaction_summary(self):
        summary = group_summary(pd.DataFrame({
            "transaction_type": ["CASH_OUT", "CASH_OUT", "PAYMENT"],
            "amount": [Decimal("12.34"), Decimal("1.00"), Decimal("3.19")],
        }), "transaction_type")
        self.assertEqual(summary.loc["CASH_OUT", "rows"], 2)
        self.assertEqual(summary.loc["CASH_OUT", "total_amount"], Decimal("13.34"))
        self.assertAlmostEqual(summary.loc["CASH_OUT", "median"], 6.67)

    def test_balance_applicability_and_inclusive_tolerance(self):
        monetary = ["amount", "sender_opening_balance", "sender_closing_balance",
                    "receiver_opening_balance", "receiver_closing_balance"]
        frame = pd.DataFrame([
            ["1", "C1", "C2", "TRANSFER", "10", "20", "10.01", "5", "15"],
            ["2", "C1", "M1", "PAYMENT", "10", "20", "10", "0", "0"],
            ["3", "C2", "C1", "CASH_IN", "10", "40", "50", "0", "0"],
            ["4", "C1", "M1", "TRANSFER", "10", "20", "10", "0", "0"],
        ], columns=["source_row_id", "sender_id", "receiver_id", "transaction_type", *monetary])
        frame[monetary] = frame[monetary].map(Decimal)
        legs = balance_reconciliation(frame, .01).set_index(["side", "source_row_id"])
        self.assertEqual(set(legs.loc["receiver"].index), {"1"})
        self.assertTrue(legs.loc[("sender", "1"), "near_nonzero"])
        self.assertEqual(legs.loc[("sender", "1"), "difference"], Decimal(".01"))
        self.assertTrue(legs.loc[("sender", "3"), "exact"])


class PostgresEDATests(unittest.TestCase):
    def test_sql_python_summary_consistency(self):
        try:
            engine = database_engine()
        except ValueError as exc:
            self.skipTest(str(exc))
        self.addCleanup(engine.dispose)
        try:
            connection = engine.connect()
        except OperationalError:
            self.skipTest("Configured PostgreSQL server could not be reached.")
        with connection, connection.begin():
            connection.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            with WORKING.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            dataset = connection.execute(text("SELECT dataset_id FROM datasets WHERE source_sha256 = :digest"),
                                         {"digest": digest}).scalar_one_or_none()
            if dataset is None:
                self.skipTest("The Phase 2 PaySim dataset has not been loaded.")
            params = {"dataset_id": str(dataset)}
            frame = pd.read_sql(text("""
                SELECT simulation_hour, transaction_type, amount
                FROM clean_transactions WHERE dataset_id = CAST(:dataset_id AS uuid)
            """), connection, params=params, coerce_float=False)
            sql = read_sql_blocks()
            results = {name: pd.read_sql(sql[name], connection, params=params, coerce_float=False)
                       for name in ("overview", "transaction_types", "hourly")}
            self.assertEqual(len(frame), 108717)
            verify_sql(frame, results)
