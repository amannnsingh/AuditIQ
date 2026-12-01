"""Run the Phase 1 PaySim profile and working dataset export."""

import argparse
from datetime import date
import json
from pathlib import Path
import tempfile

import duckdb
import yaml

from src.paysim import export_working_dataset, load_source, profile, select_window, validate_header

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Override the configured raw CSV path")
    parser.add_argument("--acquired-on", type=date.fromisoformat, required=True, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    source = args.source if args.source else ROOT / config["source_csv"]
    if not source.is_file():
        parser.error(f"Missing PaySim CSV at {source}. See docs/dataset_provenance.md.")
    columns = validate_header(source)
    output = ROOT / "data" / "processed"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as spill, duckdb.connect(config={
        "memory_limit": config["memory_limit"],
        "temp_directory": spill,
        "threads": 2,
    }) as connection:
        load_source(connection, source)
        results = profile(connection, source, columns)
        window = select_window(connection, config["target_rows"])
        results["working_dataset"] = export_working_dataset(connection, window, output)
    results["provenance"] = {
        "source_url": config["source_url"],
        "license": config["license"],
        "acquisition_date": args.acquired_on.isoformat(),
        "data_kind": "Simulated mobile-money transactions",
    }
    report = ROOT / "data" / "reports" / "initial_data_profile.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    temporary = report.with_suffix(".tmp")
    temporary.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(report)
    print(f"Profiled {results['rows']:,} rows and exported {window['rows']:,} working rows.")
    print(report)


if __name__ == "__main__":
    main()
