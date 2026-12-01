"""Canonical mappings, source readers and row-level ETL validation."""

import csv
from decimal import Decimal, InvalidOperation
from hashlib import file_digest, sha256
import json
import re
from uuid import uuid4

from openpyxl import load_workbook

REQUIRED = ("transaction_type", "amount", "sender_id", "receiver_id")
BALANCES = (
    "sender_opening_balance", "sender_closing_balance",
    "receiver_opening_balance", "receiver_closing_balance",
)
OPTIONAL = ("source_row_id", "simulation_hour", "currency", *BALANCES)
FIELDS = REQUIRED + OPTIONAL
PAYSIM_MAPPING = dict(zip(
    ("source_row_id", "simulation_hour", *REQUIRED, *BALANCES),
    ("source_row_id", "step", "type", "amount", "nameOrig", "nameDest",
     "oldbalanceOrg", "newbalanceOrig", "oldbalanceDest", "newbalanceDest"),
    strict=True,
))
PAYSIM_TYPES = frozenset(("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"))
LABEL_HEADERS = {"isfraud", "isflaggedfraud", "is_fraud", "is_flagged_fraud"}
DECIMAL_FORMAT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
MAX_HOUR = 2_147_483_647


class InputError(ValueError):
    """Source data cannot be processed safely."""


class Formula(str):
    """An XLSX formula, preserved in the quarantine payload."""


class MalformedCsv:
    def __init__(self, lines):
        self.lines = lines


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def source_records(path):
    """Yield header and data records with stable one-based data record numbers."""
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            lines = []

            def tracked_lines():
                for line in stream:
                    lines.append(line)
                    yield line

            reader = csv.reader(tracked_lines(), strict=True)
            try:
                for row in reader:
                    lines.clear()
                    yield row
            except csv.Error as exc:
                yield MalformedCsv(lines)
                raise InputError(f"Malformed CSV near physical line {reader.line_num}: {exc}") from exc
        return
    if path.suffix.lower() != ".xlsx":
        raise InputError("Supported formats are UTF-8 CSV and XLSX.")
    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        for row in workbook.worksheets[0].iter_rows():
            yield [
                Formula(cell.value) if cell.data_type == "f" else
                str(cell.value) if cell.value is not None else ""
                for cell in row
            ]
    finally:
        workbook.close()


def header_positions(header, mapping):
    if isinstance(header, MalformedCsv):
        raise InputError("Malformed CSV header.")
    if not header or any(not name.strip() or isinstance(name, Formula) for name in header) or len(set(header)) != len(header):
        raise InputError("The source needs a nonempty header with unique, nonblank names.")
    if set(mapping) - set(FIELDS) or any(not isinstance(v, str) for v in mapping.values()):
        raise InputError("Mapping keys must be canonical fields with source header names as values.")
    if len(set(mapping.values())) != len(mapping):
        raise InputError("Each source column may map to only one canonical field.")
    if any(name.strip().lower() in LABEL_HEADERS for name in header):
        raise InputError("Fraud labels belong in a separate evaluation CSV.")
    missing = [field for field in REQUIRED if mapping.get(field) not in header]
    missing += [field for field in mapping if field not in REQUIRED and mapping[field] not in header]
    if missing:
        raise InputError(f"Missing mapped columns: {', '.join(missing)}")
    return {field: header.index(name) for field, name in mapping.items()}


def validate_row(values, allowed_types, require_hour):
    failures = []
    transaction = {field: None for field in FIELDS}
    for field, value in values.items():
        if not value.strip():
            if field in REQUIRED or field == "source_row_id" or (field == "simulation_hour" and require_hour):
                failures.append((field, "missing_required_value"))
            continue
        if "\x00" in value or isinstance(value, Formula):
            failures.append((field, "invalid_text_or_formula"))
            continue
        if field in ("amount", *BALANCES):
            try:
                number = Decimal(value.strip())
            except InvalidOperation:
                failures.append((field, "invalid_numeric"))
                continue
            if not number.is_finite():
                failures.append((field, "non_finite_numeric"))
            elif not DECIMAL_FORMAT.fullmatch(value.strip()):
                failures.append((field, "invalid_numeric"))
            elif number and (number.adjusted() >= 131072 or number.as_tuple().exponent < -16383):
                failures.append((field, "numeric_out_of_range"))
            elif field == "amount" and number < 0:
                failures.append((field, "negative_amount"))
            else:
                transaction[field] = number if number else Decimal(0)
        elif field == "simulation_hour":
            hour = value.strip()
            if not re.fullmatch(r"[0-9]{1,10}", hour) or not 1 <= int(hour) <= MAX_HOUR:
                failures.append((field, "invalid_simulation_hour"))
            else:
                transaction[field] = int(hour)
        elif field == "transaction_type":
            transaction[field] = value.strip().upper()
            if allowed_types is not None and transaction[field] not in allowed_types:
                failures.append((field, "unsupported_transaction_type"))
        elif field == "currency":
            if not re.fullmatch(r"[A-Za-z]{3}", value.strip()):
                failures.append((field, "invalid_currency_code"))
            else:
                transaction[field] = value.strip().upper()
        else:
            transaction[field] = value
    return transaction, failures


def scan(path, mapping, allowed_types, require_hour, metrics, outcomes):
    """Yield one accepted transaction or a list of issues for each input record."""
    seen_records = set()
    used_ids = set()
    records = source_records(path)
    header = next(records, [])
    positions = header_positions(header, mapping)
    for number, row in enumerate(records, 1):
        metrics["input_rows"] += 1
        generated_id = str(number) if "source_row_id" not in positions else None
        source_id = generated_id
        duplicate = False
        if isinstance(row, MalformedCsv):
            failures = [("_record", "malformed_csv_syntax")]
            transaction = None
            row = row.lines
        elif len(row) != len(header):
            failures = [("_record", "malformed_record")]
            transaction = None
            id_position = positions.get("source_row_id", len(row))
            if id_position < len(row) and row[id_position].strip():
                source_id = row[id_position]
        else:
            values = {field: row[index] for field, index in positions.items()}
            if "source_row_id" in values and values["source_row_id"].strip():
                source_id = values["source_row_id"]
            fingerprint = sha256(json.dumps(row, ensure_ascii=False).encode("utf-8")).digest()
            duplicate = fingerprint in seen_records
            seen_records.add(fingerprint)
            transaction, failures = validate_row(values, allowed_types, require_hour)
            if duplicate:
                failures.append(("_record", "exact_duplicate_record"))
            elif source_id is not None and source_id in used_ids:
                failures.append(("source_row_id", "duplicate_source_row_id"))

        if source_id is not None and "\x00" in source_id:
            source_id = None
        if failures:
            metrics["duplicate_rows" if duplicate else "rejected_rows"] += 1
            issues = [
                {"issue_id": uuid4().hex, "record_number": number, "source_row_id": source_id,
                 "field": field, "reason": reason, "severity": "error",
                 "raw_record": {"header": header, "values": row} if index == 0 else None}
                for index, (field, reason) in enumerate(failures)
            ]
            if outcomes is not None and source_id is not None:
                outcomes[source_id] = None if source_id in outcomes else ("quarantined", issues[0]["issue_id"])
            if source_id is not None:
                used_ids.add(source_id)
            yield None, issues
        else:
            metrics["valid_rows"] += 1
            used_ids.add(source_id)
            if outcomes is not None:
                outcomes[source_id] = ("accepted", None)
            yield dict(transaction, source_row_id=source_id), []


def evaluation_records(path, outcomes, metrics):
    records = source_records(path)
    header = next(records, [])
    expected = ("source_row_id", "isFraud", "isFlaggedFraud")
    if isinstance(header, MalformedCsv) or sorted(header) != sorted(expected):
        raise InputError("Evaluation CSV must contain source_row_id, isFraud and isFlaggedFraud.")
    order = [header.index(field) for field in expected]
    for row in records:
        if isinstance(row, MalformedCsv) or len(row) != 3:
            raise InputError("Malformed evaluation record.")
        source_id, fraud, flagged = [row[index] for index in order]
        if fraud not in {"0", "1"} or flagged not in {"0", "1"}:
            raise InputError("Evaluation labels must be 0 or 1.")
        if outcomes.get(source_id) is None:
            raise InputError("Evaluation row has an unknown, ambiguous or repeated source row ID.")
        target, issue_id = outcomes.pop(source_id)
        metrics["evaluation_rows"] += 1
        metrics["is_fraud_positive"] += int(fraud)
        metrics["is_flagged_fraud_positive"] += int(flagged)
        metrics["evaluation_quarantined_rows"] += target == "quarantined"
        yield {
            "source_row_id": source_id, "is_fraud": fraud == "1", "is_flagged_fraud": flagged == "1",
            "transaction_source_row_id": source_id if target == "accepted" else None,
            "quarantine_issue_id": issue_id,
        }
    if outcomes or metrics["evaluation_rows"] != metrics["input_rows"]:
        raise InputError("Evaluation CSV must cover every input record exactly once.")


def batches(records, size):
    batch = []
    try:
        for record in records:
            batch.append(record)
            if len(batch) == size:
                yield batch
                batch = []
    except InputError:
        if batch:
            yield batch
        raise
    if batch:
        yield batch
