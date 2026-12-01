import csv
from pathlib import Path
import tempfile
import unittest

import duckdb

from src.paysim import (
    AUDIT_COLUMNS, LABEL_COLUMNS, SOURCE_COLUMNS, export_working_dataset,
    load_source, select_window, validate_header,
)

SOURCE = Path(__file__).resolve().parents[1] / "data/raw/PS_20174392719_1491204439457_log.csv"
TEST_DIRECTORY = Path(__file__).resolve().parent


class HeaderTests(unittest.TestCase):
    def test_missing_required_column_is_rejected(self):
        with tempfile.TemporaryDirectory(dir=TEST_DIRECTORY) as directory:
            path = Path(directory) / "header.csv"
            path.write_text(",".join(SOURCE_COLUMNS[:-1]) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Expected PaySim header"):
                validate_header(path)


@unittest.skipUnless(SOURCE.is_file(), "Download the original PaySim CSV to run data tests")
class WorkingDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(dir=TEST_DIRECTORY)
        cls.addClassCleanup(temporary.cleanup)
        cls.directory = Path(temporary.name)
        cls.source_rows = []
        with SOURCE.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                if int(row["step"]) >= 4:
                    break
                cls.source_rows.append(row)
        subset = cls.directory / "first_three_hours.csv"
        with subset.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=SOURCE_COLUMNS)
            writer.writeheader()
            writer.writerows(cls.source_rows)
        cls.connection = duckdb.connect()
        cls.addClassCleanup(cls.connection.close)
        load_source(cls.connection, subset)
        first_two_hours = sum(int(row["step"]) <= 2 for row in cls.source_rows)
        cls.window = select_window(cls.connection, first_two_hours + 1)
        export_working_dataset(cls.connection, cls.window, cls.directory)

    def read_export(self, filename):
        with (self.directory / filename).open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            return reader.fieldnames, list(reader)

    def test_required_dataset_columns(self):
        self.assertEqual(set(validate_header(SOURCE)), set(SOURCE_COLUMNS))

    def test_working_dataset_uses_complete_steps(self):
        _, output = self.read_export("working_transactions.csv")
        expected = [row for row in self.source_rows if int(row["step"]) <= 2]
        self.assertEqual((self.window["start_step"], self.window["end_step"]), (1, 2))
        self.assertGreater(len(expected), 0)
        self.assertEqual(len(output), len(expected))
        self.assertEqual({row["step"] for row in output}, {"1", "2"})

    def test_original_values_and_row_ids_are_preserved(self):
        _, audit = self.read_export("working_transactions.csv")
        _, labels = self.read_export("working_evaluation_labels.csv")
        for expected_id, (row, label) in enumerate(zip(audit, labels, strict=True), start=1):
            self.assertEqual(row["source_row_id"], str(expected_id))
            self.assertEqual(label["source_row_id"], str(expected_id))
            source = self.source_rows[expected_id - 1]
            self.assertEqual(row | label, source | {"source_row_id": str(expected_id)})

    def test_selection_and_export_are_reproducible(self):
        repeated = select_window(self.connection, self.window["target_rows"])
        self.assertEqual(repeated, self.window)
        repeat_directory = self.directory / "repeat"
        export_working_dataset(self.connection, repeated, repeat_directory)
        for filename in ("working_transactions.csv", "working_evaluation_labels.csv"):
            self.assertEqual(
                (self.directory / filename).read_bytes(),
                (repeat_directory / filename).read_bytes(),
            )

    def test_fraud_labels_are_excluded_from_audit_input(self):
        fields, _ = self.read_export("working_transactions.csv")
        labels, _ = self.read_export("working_evaluation_labels.csv")
        self.assertEqual(fields, ["source_row_id", *AUDIT_COLUMNS])
        self.assertEqual(labels, ["source_row_id", *LABEL_COLUMNS])
        self.assertTrue(set(fields).isdisjoint(LABEL_COLUMNS))
