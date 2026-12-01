"""Workspace actions shared by Streamlit pages and integration tests."""

from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path, PureWindowsPath
import re
import tempfile
from zipfile import BadZipFile, ZipFile

from sqlalchemy import text

from src.audit import run_audit
from src.audit_rules import configure
from src.etl import run_pipeline
from src.etl_validation import MalformedCsv, header_positions, source_records
from src.risk import create_profile, score_audit
from src.risk_config import canonical, validate_configuration
from src.workspace import rows

MAX_FILE = 20 * 1024 ** 2
MAX_ROWS = 50_000
MAX_EXPANDED_XLSX = 100 * 1024 ** 2


@contextmanager
def uploaded_file(filename, content):
    basename = PureWindowsPath(filename).name
    suffix = Path(basename).suffix.lower()
    if suffix not in {".csv", ".xlsx"} or not content or len(content) > MAX_FILE:
        raise ValueError("Choose a nonempty CSV or XLSX file up to 20 MiB.")
    if suffix == ".csv" and (b"\x00" in content or content.startswith(b"PK\x03\x04")):
        raise ValueError("CSV uploads must contain UTF-8 text.")
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(basename).stem)[:90]
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"upload_{stem}{suffix}"
        path.write_bytes(content)
        if suffix == ".xlsx":
            try:
                with ZipFile(path) as archive:
                    if ("xl/workbook.xml" not in archive.namelist() or
                            sum(item.file_size for item in archive.infolist()) > MAX_EXPANDED_XLSX):
                        raise ValueError("Invalid XLSX or decompressed file larger than 100 MiB.")
            except BadZipFile as exc:
                raise ValueError("The file is not a valid XLSX workbook.") from exc
        yield path


def inspect_upload(path, mapping=None):
    with closing(source_records(path)) as records:
        header = next(records, [])
        if isinstance(header, MalformedCsv) or not header or any(not name.strip() for name in header) or len(set(header)) != len(header):
            raise ValueError("Headers must be nonempty and unique.")
        if mapping is not None:
            header_positions(header, mapping)
        sample = []
        count = 0
        for count, line in enumerate(records, 1):
            if isinstance(line, MalformedCsv):
                raise ValueError("The CSV contains malformed quoting. Fix the file before uploading.")
            if count > MAX_ROWS:
                raise ValueError(f"Uploads are limited to {MAX_ROWS:,} data rows.")
            if count <= 12:
                sample.append(dict(zip(header, (line + [""] * len(header))[:len(header)])))
        if not count:
            raise ValueError("The file has a header but no data rows.")
        return header, sample, count


def upload_signature(content, mapping):
    return sha256(content + canonical(mapping).encode("ascii")).hexdigest()


def upload_state(connection, content):
    digest = sha256(content).hexdigest()
    return rows(connection, """
        SELECT d.dataset_id, d.source_filename, r.status, r.valid_rows FROM datasets d
        JOIN etl_runs r USING (dataset_id)
        WHERE d.source_sha256 = :digest AND r.status = 'loaded'
    """, {"digest": digest})


def validate_or_load(filename, content, mapping, *, engine=None):
    with uploaded_file(filename, content) as path:
        inspect_upload(path, mapping)
        return run_pipeline(path, mapping=mapping, engine=engine)


def applicability(connection, dataset_id):
    counts = rows(connection, """
        SELECT d.source_kind, count(t.source_row_id) AS rows, count(t.simulation_hour) AS with_hour,
               count(t.sender_opening_balance) FILTER (WHERE t.sender_closing_balance IS NOT NULL) AS with_sender_balances,
               count(t.receiver_opening_balance) FILTER (WHERE t.receiver_closing_balance IS NOT NULL) AS with_receiver_balances
        FROM datasets d LEFT JOIN clean_transactions t USING (dataset_id)
        WHERE d.dataset_id = :id GROUP BY d.source_kind
    """, {"id": dataset_id})
    hours = connection.execute(text("""
        SELECT DISTINCT simulation_hour FROM clean_transactions
        WHERE dataset_id = :id AND simulation_hour IS NOT NULL ORDER BY 1
    """), {"id": dataset_id}).scalars()
    longest = running = 0
    previous = None
    for hour in hours:
        running = running + 1 if previous == hour - 1 else 1
        longest = max(longest, running)
        previous = hour
    if not counts:
        raise ValueError("Dataset unavailable.")
    return counts[0] | {"longest_history": longest}


def audit_policy(connection, dataset_id, calibration, overrides):
    settings = configure(list(overrides), overrides)
    info = applicability(connection, dataset_id)
    if connection.execute(text("SELECT 1 FROM evaluation_runs WHERE dataset_id = :id"),
                          {"id": dataset_id}).first():
        raise ValueError("The frozen holdout is view-only for audit and scoring. Switch to Development or an upload.")
    if not info["rows"]:
        raise ValueError("This dataset has no accepted transactions.")
    if calibration and info["source_kind"] != "paysim":
        raise ValueError("Use fixed amount thresholds for uploads. PaySim calibration is scoped to PaySim.")
    if settings.get("R03", {}).get("enabled") and info["source_kind"] != "paysim":
        raise ValueError("R03 uses PaySim balance directions and is unavailable for this upload.")
    return settings, info


def execute_audit(engine, dataset_id, calibration, overrides):
    with engine.connect() as connection:
        settings, _ = audit_policy(connection, dataset_id, calibration, overrides)
    return run_audit(engine, dataset_id, calibration, list(settings), settings)


def execute_scoring(engine, audit_id, configuration):
    validate_configuration(configuration)
    profile = create_profile(engine, configuration)
    return score_audit(engine, audit_id, profile["profile_id"])
