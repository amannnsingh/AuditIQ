"""Audit IQ Phase 2 command-line entry point."""

import argparse
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from src.database import database_engine, initialize_database
from src.etl import DEFAULT_LABELS, DEFAULT_REPORTS, DEFAULT_SOURCE, run_pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check-db", help="Test configured PostgreSQL credentials")
    commands.add_parser("init-db", help="Apply versioned PostgreSQL migrations")
    for name in ("validate", "load"):
        sub = commands.add_parser(name)
        sub.add_argument("--source", type=Path, help="CSV or XLSX upload. Omit for the PaySim working files.")
        sub.add_argument("--labels", type=Path, help="Separate evaluation label CSV")
        sub.add_argument("--paysim", action="store_true", help="Use the PaySim layout on a custom window")
        sub.add_argument("--features-only", action="store_true", help="Explicitly ingest a PaySim feature export without labels")
        sub.add_argument("--mapping", type=Path, help="JSON mapping from canonical names to source headers")
        sub.add_argument("--allowed-type", action="append", help="Allowed upload category, repeat for each type")
        sub.add_argument("--reports", type=Path, default=DEFAULT_REPORTS)
        sub.add_argument("--batch-size", type=int, default=2000)
    args = parser.parse_args()
    engine = None
    try:
        if args.command != "validate":
            engine = database_engine()
        if args.command == "check-db":
            with engine.connect() as connection:
                version = connection.execute(text("SHOW server_version")).scalar_one()
            print(f"PostgreSQL connection verified (server {version}).")
        elif args.command == "init-db":
            initialize_database(engine)
            print("PostgreSQL migrations applied.")
        else:
            mapping = json.loads(args.mapping.read_text(encoding="utf-8-sig")) if args.mapping else None
            if mapping is not None and not isinstance(mapping, dict):
                parser.error("--mapping must point to a JSON object.")
            report = run_pipeline(
                args.source or DEFAULT_SOURCE,
                labels=args.labels or (DEFAULT_LABELS if args.source is None else None),
                mapping=mapping, paysim=args.paysim or args.source is None, engine=engine,
                features_only=args.features_only,
                allowed_types=args.allowed_type,
                reports=args.reports, batch_size=args.batch_size,
            )
            print(f"{report['status']}: {report['input_rows']:,} input, {report['inserted_rows']:,} inserted, "
                  f"{report['rejected_rows']:,} rejected, {report['duplicate_rows']:,} duplicates.")
            print(args.reports / report["run_id"] / "summary.json")
            if report["status"] == "failed":
                parser.exit(1, report["error"] + "\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    except SQLAlchemyError:
        parser.exit(1, "PostgreSQL operation failed. Check the server, connection settings and role privileges.\n")
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
