"""Plan and export only the canonical features for the designated PaySim holdout."""

import argparse
import json
import shutil

import yaml
from sqlalchemy import text

from src.calibration_window import REPORTS, WINDOWS, scan
from src.database import ROOT
from src.etl_validation import file_hash

HOLDOUT_DIR = ROOT / "data/processed/paysim_holdout_49_96"
FEATURES = HOLDOUT_DIR / "transactions.csv"
MANIFEST = HOLDOUT_DIR / "manifest.json"
PLAN = REPORTS / "holdout_plan.json"


def identify_holdout(connection, calibration_id):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if file_hash(FEATURES) != manifest["source_sha256"]:
        raise ValueError("The holdout export no longer matches its manifest.")
    scope = connection.execute(text("""
        SELECT h.dataset_id, c.dataset_id AS calibration_dataset_id, c.development_dataset_id
        FROM datasets h
        CROSS JOIN calibration_profiles c
        WHERE c.profile_id = :profile AND c.frozen_at IS NOT NULL
          AND c.raw_sha256 = :raw_hash AND c.start_hour = 11 AND c.end_hour = 48
          AND h.source_sha256 = :feature_hash AND h.source_kind = 'paysim' AND h.evaluation_sha256 IS NULL
    """), {"profile": calibration_id, "raw_hash": manifest["raw_sha256"],
           "feature_hash": manifest["source_sha256"]}).mappings().one()
    observed = connection.execute(text("""
        SELECT count(*), min(simulation_hour), max(simulation_hour)
        FROM clean_transactions WHERE dataset_id = :dataset_id
    """), scope).one()
    if tuple(observed) != (manifest["window"]["rows"], *WINDOWS["holdout"]):
        raise ValueError("The loaded holdout does not match the planned source window.")
    overlap = verify_disjoint(connection, scope)
    return dict(scope, raw_sha256=manifest["raw_sha256"], rows=observed[0], overlap=overlap)


def verify_disjoint(connection, scope):
    overlap = dict(connection.execute(text("""
        SELECT count(*) FILTER (WHERE history.dataset_id = :development_dataset_id) AS development,
               count(*) FILTER (WHERE history.dataset_id = :calibration_dataset_id) AS calibration
        FROM clean_transactions holdout
        JOIN clean_transactions history USING (source_row_id)
        WHERE holdout.dataset_id = :dataset_id
          AND history.dataset_id IN (:development_dataset_id, :calibration_dataset_id)
    """), scope).mappings().one())
    if any(overlap.values()):
        raise ValueError("Holdout source row IDs overlap an earlier window.")
    return overlap


def prepare(export):
    configuration = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    source = ROOT / configuration["source_csv"]
    REPORTS.mkdir(parents=True, exist_ok=True)
    if not export:
        planned = scan(source)
        plan = {"raw_sha256": planned["raw_sha256"], "window": planned["windows"]["holdout"],
                "scan_seconds": planned["scan_seconds"], "peak_process_bytes": planned["peak_process_bytes"],
                "free_workspace_bytes": shutil.disk_usage(ROOT).free}
        PLAN.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        return plan
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    planned = plan["window"]
    if (planned["start"], planned["end"]) != WINDOWS["holdout"]:
        raise ValueError("The plan must cover simulation hours 49–96.")
    if shutil.disk_usage(ROOT).free < 3 * (planned["estimated_feature_csv_bytes"] + planned["estimated_postgresql_bytes"]):
        raise ValueError("Insufficient workspace free space for the designated holdout.")
    HOLDOUT_DIR.mkdir(parents=True, exist_ok=True)
    if MANIFEST.exists() or FEATURES.exists():
        raise ValueError("The holdout feature export already exists.")
    stage = FEATURES.with_suffix(".tmp")
    with stage.open("wb") as output:
        actual = scan(source, output, export_window="holdout")
    if actual["raw_sha256"] != plan["raw_sha256"] or actual["windows"]["holdout"] != planned:
        raise ValueError("The raw file or holdout counts changed since planning.")
    stage.replace(FEATURES)
    manifest = {"raw_sha256": actual["raw_sha256"], "window": planned,
                "source_sha256": file_hash(FEATURES), "bytes": FEATURES.stat().st_size,
                "export_seconds": actual["scan_seconds"], "peak_process_bytes": actual["peak_process_bytes"]}
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    print(json.dumps(prepare(args.export), indent=2))


if __name__ == "__main__":
    main()
