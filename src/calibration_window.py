"""Inspect the designated PaySim windows and export only calibration features."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
import shutil

import yaml

from src.database import ROOT
from src.etl_validation import file_hash
from src.paysim import SOURCE_COLUMNS

WINDOWS = {"development": (1, 10), "calibration": (11, 48), "holdout": (49, 96)}
REPORTS = ROOT / "data/reports/audit"
CALIBRATION_DIR = ROOT / "data/processed/paysim_calibration_11_48"
CALIBRATION_CSV = CALIBRATION_DIR / "transactions.csv"
CALIBRATION_MANIFEST = CALIBRATION_DIR / "manifest.json"


def peak_memory_bytes():
    """Return peak process working set on Windows and peak RSS on Unix."""
    try:
        import resource
        import sys
    except ImportError:
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "peak_working_set", "working_set", "peak_paged", "paged", "peak_nonpaged",
                    "nonpaged", "pagefile", "peak_pagefile",
                )
            ]

        result = Counters()
        handle = ctypes.windll.kernel32.GetCurrentProcess
        handle.restype = wintypes.HANDLE
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            wintypes.HANDLE(handle()), ctypes.byref(result), ctypes.sizeof(result)
        ):
            return result.peak_working_set
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def scan(source, destination=None, *, export_window="calibration"):
    """Honor the original single-line PaySim layout and preserve record ordinals."""
    started = perf_counter()
    digest = sha256()
    counts = {name: dict(start=start, end=end, rows=0, raw_bytes=0)
              for name, (start, end) in WINDOWS.items()}
    with source.open("rb") as incoming:
        header = incoming.readline()
        digest.update(header)
        columns = header.decode("utf-8-sig").rstrip("\r\n").split(",")
        if columns != list(SOURCE_COLUMNS):
            raise ValueError("Unexpected PaySim CSV layout.")
        if destination is not None:
            destination.write(("source_row_id," + ",".join(SOURCE_COLUMNS[:-2]) + "\n").encode("ascii"))
        for source_row_id, line in enumerate(incoming, 1):
            digest.update(line)
            hour = int(line.split(b",", 1)[0])
            for name, info in counts.items():
                if info["start"] <= hour <= info["end"]:
                    info["rows"] += 1
                    info["raw_bytes"] += len(line)
                    if destination is not None and name == export_window:
                        fields = line.split(b",", 9)
                        if len(fields) != 10:
                            raise ValueError("Malformed calibration CSV record.")
                        destination.write(str(source_row_id).encode("ascii") + b"," + b",".join(fields[:9]) + b"\n")
                    break
    for info in counts.values():
        rows = info["rows"]
        info.update(
            estimated_feature_csv_bytes=round(info["raw_bytes"] * 1.15),
            estimated_postgresql_bytes=round(rows * 500),
            estimated_peak_etl_bytes=128 * 1024 ** 2 + rows * 500,
            estimated_etl_seconds=round(rows * 25 / 108717),
        )
    return {
        "raw_sha256": digest.hexdigest(), "windows": counts, "scan_seconds": perf_counter() - started,
        "peak_process_bytes": peak_memory_bytes(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    source = ROOT / config["source_csv"]
    REPORTS.mkdir(parents=True, exist_ok=True)
    plan_file = REPORTS / "window_plan.json"
    if not args.export:
        result = scan(source)
        result["workspace_free_bytes"] = shutil.disk_usage(ROOT).free
        plan_file.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
        return
    if not plan_file.is_file():
        parser.error("Run the window plan before exporting.")
    plan = json.loads(plan_file.read_text(encoding="utf-8"))
    estimate = plan["windows"]["calibration"]
    if shutil.disk_usage(ROOT).free < 3 * (estimate["estimated_feature_csv_bytes"] + estimate["estimated_postgresql_bytes"]):
        parser.error("Insufficient local disk headroom for calibration.")
    CALIBRATION_DIR.mkdir(parents=True, exist_ok=True)
    if CALIBRATION_MANIFEST.exists() or CALIBRATION_CSV.exists():
        parser.error("Calibration export already exists.")
    temporary = CALIBRATION_DIR / "transactions.tmp"
    with temporary.open("wb") as stream:
        result = scan(source, stream)
    if result["raw_sha256"] != plan["raw_sha256"] or result["windows"] != plan["windows"]:
        parser.error("The raw source changed since planning.")
    temporary.replace(CALIBRATION_CSV)
    manifest = {
        "raw_sha256": result["raw_sha256"], "window": result["windows"]["calibration"],
        "source_sha256": file_hash(CALIBRATION_CSV), "bytes": CALIBRATION_CSV.stat().st_size,
        "export_seconds": result["scan_seconds"], "peak_process_bytes": result["peak_process_bytes"],
    }
    CALIBRATION_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
