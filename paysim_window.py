"""Plan or export a separate PaySim dataset covering complete simulation hours."""

import argparse
import json
from pathlib import Path
import tempfile

import duckdb
import yaml

from src.paysim import export_working_dataset, load_source, validate_header

ROOT = Path(__file__).resolve().parent


def plan_window(connection, source, start, end):
    rows, observed = connection.execute("""
        SELECT count(*), count(DISTINCT step::BIGINT)
        FROM read_csv(?, header = true, all_varchar = true)
        WHERE step::BIGINT BETWEEN ? AND ?
    """, [str(source), start, end]).fetchone()
    return {"start_step": start, "end_step": end, "hours": end - start + 1,
            "observed_hours": observed, "rows": rows, "target_rows": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=int)
    parser.add_argument("--end", type=int)
    parser.add_argument("--write", action="store_true", help="Export after reporting size")
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    start = args.start if args.start is not None else config["evaluation_window"]["start"]
    end = args.end if args.end is not None else config["evaluation_window"]["end"]
    if not 1 <= start <= end:
        parser.error("Choose a positive start hour and an inclusive end at or after it.")
    source = ROOT / config["source_csv"]
    validate_header(source)
    parent = ROOT / "data" / "processed"
    output = parent / f"paysim_hours_{start}_{end}"
    if args.write and output.exists():
        parser.error(f"Window output already exists: {output}")
    with tempfile.TemporaryDirectory(dir=parent) as spill, duckdb.connect(config={
        "memory_limit": config["memory_limit"], "temp_directory": spill, "threads": 2,
    }) as connection:
        window = plan_window(connection, source, start, end)
        print(json.dumps(window, indent=2), flush=True)
        print(f"DuckDB memory setting: {config['memory_limit']}. Full-source reads may spill to disk.", flush=True)
        print("ETL memory also grows with the number of row IDs, record fingerprints and label links.", flush=True)
        if not args.write:
            return
        if not window["rows"]:
            parser.error("The selected window has no transactions.")
        load_source(connection, source)
        output.mkdir()
        export_working_dataset(connection, window, output)
        print(output)


if __name__ == "__main__":
    main()
