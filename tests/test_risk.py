import csv
from copy import deepcopy
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from src.audit import run_audit
from src.database import database_engine, initialize_database
from src.etl import run_pipeline
from src.evaluation import compare_fingerprint, evaluate, freeze_predictions, release_labels
from src.evaluation_metrics import confusion, ranking
from src.holdout import verify_disjoint
from src.paysim import SOURCE_COLUMNS
from src.risk import create_profile, score_audit, write_scores
from src.risk_config import DEFAULT_CONFIGURATION, category_for, max_attainable, score_transaction, validate_configuration

ROOT = Path(__file__).resolve().parent
CONFIG = DEFAULT_CONFIGURATION


class RiskTests(unittest.TestCase):
    def test_weights_deduplication_and_group_cap_reconstruction(self):
        row = score_transaction(["R02", "R02", "R04"], [], {"R02", "R04"}, {"R02", "R04"}, CONFIG)
        self.assertEqual((row["raw_score"], row["amount_cap_adjustment"], row["final_score"]), (50, 10, 40))
        self.assertEqual(sum(row["contributions"].values()) - row["amount_cap_adjustment"]
                         - row["overall_cap_adjustment"], row["final_score"])

    def test_overall_cap_and_config_validation(self):
        config = deepcopy(CONFIG)
        config["weights"]["R01"] = 90
        row = score_transaction(["R01", "R02", "R04"], [], {"R01", "R02", "R04"},
                                {"R01", "R02", "R04"}, config)
        self.assertEqual((row["raw_score"], row["overall_cap_adjustment"], row["final_score"]), (140, 30, 100))
        config["weights"]["R03"] = 1
        with self.assertRaises(ValueError):
            validate_configuration(config)
        config = deepcopy(CONFIG)
        config["category_maxima"]["medium"] = 24
        with self.assertRaises(ValueError):
            validate_configuration(config)

    def test_category_boundaries_and_maximum(self):
        scores = [0, 1, 24, 25, 39, 40, 69, 70, 100]
        self.assertEqual([category_for(score, True, CONFIG) for score in scores],
                         ["no_review_trigger", "low", "low", "medium", "medium", "high", "high", "critical", "critical"])
        self.assertEqual(max_attainable({"R01", "R02", "R03", "R04"}, CONFIG), 70)
        self.assertEqual(max_attainable({"R01", "R02", "R03", "R04", "R05"}, CONFIG), 100)

    def test_diagnostics_disabled_and_missing_controls_do_not_add_points(self):
        result = score_transaction(["R05"], ["R03"], {"R03"}, {"R03", "R02"}, CONFIG)
        self.assertEqual(result["category"], "not_evaluated")
        self.assertEqual((result["final_score"], result["triggered_review_rules"]), (0, []))
        self.assertEqual(result["diagnostic_rules"], ["R03"])
        evaluated = score_transaction([], ["R03"], {"R02", "R03"}, {"R02", "R03"}, CONFIG)
        self.assertEqual(evaluated["category"], "no_review_trigger")

    def test_confusion_and_zero_denominators(self):
        rows = [{"is_fraud": positive, "trigger": trigger, "amount": Decimal(amount)}
                for positive, trigger, amount in [(True, True, 3), (False, True, 4),
                                                   (True, False, 7), (False, False, 5)]]
        result = confusion(rows, lambda row: row["trigger"])
        self.assertEqual([result[key] for key in ("tp", "fp", "tn", "fn")], [1, 1, 1, 1])
        self.assertEqual((result["precision"], result["recall"], result["f1"], result["lift"]), (.5, .5, .5, 1))
        self.assertAlmostEqual(result["fraud_value_coverage"], .3)
        empty = confusion([], lambda row: False)
        self.assertTrue(all(empty[key] is None for key in ("precision", "recall", "f1", "lift")))

    def test_ranking_ties_and_undefined_auc(self):
        rows = [{"source_row_id": str(i), "final_score": score, "is_fraud": flag, "amount": 1}
                for i, (score, flag) in enumerate(((40, True), (40, False), (25, True), (0, False)))]
        result = ranking(rows)
        self.assertAlmostEqual(result["average_precision"], .5 * .5 + .5 * 2 / 3)
        self.assertAlmostEqual(result["roc_auc"], .625)
        self.assertEqual(result, ranking(list(reversed(rows))))
        tied = [{"source_row_id": f"{i:03}", "final_score": 0, "is_fraud": i >= 100, "amount": 1}
                for i in range(102)]
        capacity = ranking(tied)["capacities"]["top_100"]
        self.assertEqual((capacity["tp"], capacity["tie_min_tp"], capacity["tie_max_tp"]), (0, 0, 2))
        self.assertIsNone(ranking([dict(rows[0], is_fraud=False)])["roc_auc"])

    def test_fingerprint_mismatch_stops_release(self):
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            compare_fingerprint(("modified", 5), "stored", 5)


class PostgresRiskTests(unittest.TestCase):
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
        schema = f"audit_phase5_test_{uuid4().hex}"
        with admin.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")

        def drop():
            with admin.begin() as connection:
                connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")

        cls.addClassCleanup(drop)
        cls.engine = database_engine()

        @event.listens_for(cls.engine, "connect")
        def select_test_schema(connection, _):
            with connection.cursor() as cursor:
                cursor.execute(f"SET search_path TO {schema}")
            connection.commit()

        cls.addClassCleanup(cls.engine.dispose)
        initialize_database(cls.engine)

    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)

    def dataset(self, row_id, hour, amount):
        path = self.directory / f"fixture_{row_id}_{amount}.csv"
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["source_row_id", *SOURCE_COLUMNS[:-2]])
            writer.writerow([row_id, hour, "TRANSFER", amount, "C1", "100", "50", "C2", "0", "0"])
        result = run_pipeline(path, paysim=True, features_only=True, engine=self.engine, reports=self.directory)
        self.assertIn(result["status"], {"loaded", "skipped"}, result)
        return result["dataset_id"]

    def test_immutable_scores_and_atomic_rollback(self):
        dataset = self.dataset("1", 1, 100)
        audit = run_audit(self.engine, dataset, None, ["R02", "R04"],
                          {rule: {"fixed_thresholds": {"TRANSFER": "90"}} for rule in ("R02", "R04")}, self.directory)
        profile = create_profile(self.engine, CONFIG)

        def injected(connection, records):
            write_scores(connection, records)
            raise RuntimeError("Controlled failure after writing")

        with patch("src.risk.write_scores", side_effect=injected), self.assertRaises(RuntimeError):
            score_audit(self.engine, audit["run_id"], profile["profile_id"])
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text(
                "SELECT count(*) FROM risk_scoring_runs WHERE audit_run_id = :id"), {"id": audit["run_id"]}
            ).scalar_one(), 0)
        result = score_audit(self.engine, audit["run_id"], profile["profile_id"])
        self.assertEqual(result["score_distribution"], {40: 1})
        with self.assertRaises(SQLAlchemyError), self.engine.begin() as connection:
            connection.execute(text(
                "UPDATE risk_scores SET final_score = 0 WHERE scoring_run_id = :id"), {"id": result["scoring_run_id"]})
        with self.assertRaises(SQLAlchemyError), self.engine.begin() as connection:
            connection.execute(text(
                "UPDATE risk_scoring_profiles SET configuration_version = 'changed' WHERE profile_id = :id"),
                {"id": profile["profile_id"]})

    def test_overlap_and_fingerprint_gated_label_release(self):
        dev = self.dataset("1", 1, 20)
        cal = self.dataset("3", 11, 30)
        holdout = self.dataset("2", 49, 40)
        raw = self.directory / "fixture_raw.csv"
        with raw.open("w", encoding="ascii", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(SOURCE_COLUMNS)
            writer.writerow([1, "TRANSFER", 20, "C1", 100, 50, "C2", 0, 0, 0, 0])
            writer.writerow([49, "TRANSFER", 40, "C1", 100, 50, "C2", 0, 0, 1, 0])
        with raw.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        (self.directory / "config.yaml").write_text("source_csv: fixture_raw.csv\n", encoding="utf-8")
        scope = {"dataset_id": holdout, "development_dataset_id": dev, "calibration_dataset_id": cal}
        with self.engine.begin() as connection:
            self.assertEqual(verify_disjoint(connection, scope), {"development": 0, "calibration": 0})
            with self.assertRaisesRegex(ValueError, "overlap"):
                verify_disjoint(connection, dict(scope, development_dataset_id=holdout))
            calibration = uuid4()
            connection.execute(text("""
                INSERT INTO calibration_profiles (
                    profile_id, dataset_id, development_dataset_id, raw_sha256, start_hour, end_hour, rows,
                    method, configuration_version, options, frozen_at
                ) VALUES (:profile, :cal, :dev, :sha, 11, 48, 1, 'fixture', 'fixture',
                          CAST(:options AS jsonb), clock_timestamp())
            """), {"profile": calibration, "cal": cal, "dev": dev, "sha": digest,
                   "options": json.dumps({"minimum_sample": 1000, "currency": None})})
        overrides = {"R02": {"fixed_thresholds": {"TRANSFER": "10"}}}
        profile = create_profile(self.engine, CONFIG)
        scores = []
        for dataset in (dev, holdout):
            audit = run_audit(self.engine, dataset, calibration, ["R02", "R05"], overrides, self.directory)
            # The two score runs must not need access to the label relation.
            with self.engine.begin() as connection:
                connection.exec_driver_sql("ALTER TABLE evaluation_labels RENAME TO hidden_labels")
            try:
                scores.append(score_audit(self.engine, audit["run_id"], profile["profile_id"]))
            finally:
                with self.engine.begin() as connection:
                    connection.exec_driver_sql("ALTER TABLE hidden_labels RENAME TO evaluation_labels")
        with self.assertRaisesRegex(ValueError, "frozen"):
            release_labels(self.engine, uuid4(), self.directory)
        fake_scope = dict(scope, dataset_id=scores[1]["dataset_id"], development_dataset_id=scores[0]["dataset_id"],
                          rows=1, raw_sha256=digest, overlap={"development": 0, "calibration": 0})
        with patch("src.evaluation.identify_holdout", return_value=fake_scope):
            frozen = freeze_predictions(self.engine, scores[1]["scoring_run_id"], scores[0]["scoring_run_id"],
                                        self.directory)
        identifier = frozen["evaluation_run_id"]
        path = self.directory / str(identifier) / "predictions.jsonl"
        original = path.read_bytes()
        path.write_bytes(original + b"changed")
        with patch("src.evaluation.extract_labels") as extractor, self.assertRaisesRegex(ValueError, "hash"):
            release_labels(self.engine, identifier, self.directory)
        extractor.assert_not_called()
        path.write_bytes(original)
        with patch("src.evaluation.ROOT", self.directory):
            loaded = release_labels(self.engine, identifier, self.directory)
        verified = evaluate(self.engine, identifier, self.directory)
        self.assertEqual(verified["status"], "evaluated")
        self.assertEqual(loaded["prediction_fingerprint"], verified["prediction_fingerprint"])
        with self.engine.connect() as connection:
            label = connection.execute(text("""
                SELECT l.source_row_id, l.is_fraud, l.transaction_source_row_id
                FROM evaluation_labels l WHERE l.dataset_id = :id
            """), {"id": holdout}).one()
            self.assertEqual(tuple(label), ("2", True, "2"))
        with self.assertRaises(SQLAlchemyError), self.engine.begin() as connection:
            connection.execute(text("UPDATE evaluation_labels SET is_fraud = false WHERE dataset_id = :id"),
                               {"id": holdout})
