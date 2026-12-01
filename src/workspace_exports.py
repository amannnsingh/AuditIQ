"""Bounded report exports with explicit provenance and spreadsheet-safe text."""

import csv
from datetime import datetime, timezone
from decimal import Decimal
import html
import io
import json

from openpyxl import Workbook

from src.workspace import MAX_EXPORT


def spreadsheet_value(value):
    if value is None or type(value) in (int, float, bool):
        return value
    if isinstance(value, Decimal):
        return str(value) if len(value.as_tuple().digits) > 15 else value
    if isinstance(value, (dict, tuple, list)):
        value = json.dumps(value, ensure_ascii=False, default=str)
    if hasattr(value, "isoformat"):
        value = value.isoformat()
    text = str(value).replace("\x00", "")
    # Preserve literal text in Excel, including leading control whitespace and BOM.
    if text.startswith(("\t", "\r", "\n")) or text.lstrip(" \t\r\n\ufeff").startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def metadata(scope, filters, label):
    from dataclasses import asdict

    return {"dataset_id": scope.dataset_id, "audit_run_id": scope.audit_id, "scoring_run_id": scope.scoring_id,
            "configuration_version": scope.version, "applied_filters": asdict(filters),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(), "report": label,
            "limitations": "Local audit evidence. PaySim is simulated and its currency is unspecified. Findings require review."}


def files(data, meta):
    if len(data) > MAX_EXPORT:
        raise ValueError(f"Filter this export to at most {MAX_EXPORT:,} rows.")
    columns = list(dict.fromkeys(key for row in data for key in row))
    meta_names = [f"export_{key}" for key in meta]
    output = io.StringIO(newline="")
    csv_writer = csv.writer(output)
    csv_writer.writerow([spreadsheet_value(header) for header in (*columns, *meta_names)])
    extra = [spreadsheet_value(value) for value in meta.values()]
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Results")
    if columns:
        sheet.append([spreadsheet_value(header) for header in columns])
    for row in data:
        values = [spreadsheet_value(row.get(key)) for key in columns]
        csv_writer.writerow([*values, *extra])
        sheet.append(values)
    if not data:
        csv_writer.writerow(extra)
    manifest = workbook.create_sheet("Provenance")
    for key, value in zip(meta, extra, strict=True):
        manifest.append([key, value])
    target = io.BytesIO()
    workbook.save(target)
    return output.getvalue().encode("utf-8-sig"), target.getvalue()


def audit_html(data, meta):
    escape = lambda value: html.escape(str(value))
    columns = list(dict.fromkeys(key for row in data for key in row))
    details = "".join(f"<dt>{escape(key.replace('_', ' ').title())}</dt><dd>{escape(value)}</dd>"
                      for key, value in meta.items())
    headers = "".join(f"<th>{escape(col)}</th>" for col in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape(row.get(key, ''))}</td>" for key in columns) + "</tr>"
                   for row in data)
    return (f"<!doctype html><html lang='en'><meta charset='utf-8'><title>Audit IQ report</title>"
            f"<style>body{{font:16px system-ui;color:#12233b;margin:3rem}}table{{border-collapse:collapse}}"
            f"td,th{{padding:.55rem;border:1px solid #cbd5e1;text-align:left}}</style>"
            f"<h1>Audit IQ audit summary</h1><dl>{details}</dl><table><thead><tr>{headers}</tr></thead>"
            f"<tbody>{body}</tbody></table></html>").encode("utf-8")
