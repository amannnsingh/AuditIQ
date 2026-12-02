"""Exercise public entrypoint and verify released aggregate boundaries."""
from decimal import Decimal
import json
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class PublicDemoTests(unittest.TestCase):
    def test_snapshot_reconciles_and_excludes_transaction_fields(self):
        raw = (ROOT / "data" / "aggregates.json").read_text(encoding="utf-8")
        data = json.loads(raw)
        self.assertLess(len(raw.encode()), 25_000)
        for forbidden in ("sender_id", "receiver_id", "transaction_key", "source_row_id", "reviewer", "isFraud", "DB_PASSWORD"):
            self.assertNotIn(f'"{forbidden}"', raw)
        for name, count, amount in (
            ("Development", 108717, "19102540693.86"), ("Holdout", 29310, "4277631833.22"),
        ):
            cohort = data["cohorts"][name]
            self.assertEqual(cohort["totals"]["transactions"], count)
            self.assertEqual(Decimal(cohort["totals"]["recorded_value"]), Decimal(amount))
            for series in ("types", "hours", "categories"):
                self.assertEqual(sum(row["transactions"] for row in cohort[series]), count)
        strategies = {row["metric_key"]: row for row in data["evaluation"]["strategies"]}
        self.assertEqual(len(strategies), 4)
        self.assertTrue(all(sum(row[k] for k in ("tp", "fp", "tn", "fn")) == 29310 for row in strategies.values()))
        high = strategies["D_score_ge_40"]
        self.assertEqual((high["tp"], high["fp"], high["fn"], high["tn"]), (181, 271, 391, 28467))

    def test_overview_starts_and_changes_cohort(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.title[0].value, "Executive Overview")
        self.assertEqual(app.metric[0].value, "29,310")
        app.radio[0].set_value("Development").run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.metric[0].value, "108,717")

    def test_evaluation_switches_strategies_on_the_frozen_holdout(self):
        app = AppTest.from_string(
            "from public_demo.app import evaluation, load_data; evaluation(load_data()['evaluation'])",
            default_timeout=20,
        ).run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.metric[0].value, "40.04%")
        self.assertEqual(app.metric[4].value, "452")
        app.selectbox[0].set_value("A_all_findings").run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.metric[4].value, "14,201")

    def test_illustrative_walkthrough(self):
        app = AppTest.from_string("from public_demo.app import investigation; investigation()").run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("fictional", app.info[0].value)
        app.selectbox[0].set_value("Balance discrepancy")
        app.radio[0].set_value("Decide next action").run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(app.subheader[0].value, "R03 · Balance reconciliation diagnostics")
        self.assertTrue(any("data-quality review" in entry.value for entry in app.markdown))
