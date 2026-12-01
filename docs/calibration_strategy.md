# PaySim calibration and lineage

The raw source was streamed line by line to identify simulation hours, count bytes and rows, and hash the original file. The original source and the development dataset were preserved. Holdout inspection was limited to hours, row counts, and byte counts.

| Window | Hours | Rows | Raw row MB | Estimated feature CSV MB | Estimated database MB | Estimated peak client MB | Estimated ETL seconds |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 1–10 | 108,717 | 8.23 | 9.46 | 54.36 | 188.58 | 25 |
| Calibration | 11–48 | 920,776 | 70.88 | 81.51 | 460.39 | 594.61 | 212 |
| Holdout | 49–96 | 29,310 | 2.20 | 2.53 | 14.66 | 148.87 | 7 |

Estimates use 115% of raw row bytes for the feature CSV, 500 bytes per row for database storage, 128 MiB plus 500 bytes per row for client peak, and a proportional 25-second baseline from Phase 2 for ETL. Storage needs room for WAL, indexes, and temporary work. The planning scan took 6.84 seconds, peaked at 71.77 MB, and found 20.49 GB free on the workspace volume.

The calibration feature export was **73.67 MB** and took **9.17 seconds**, with a peak working set of **73.64 MB**. PostgreSQL inserted **920,776** records in **168.82 seconds**, with **zero rejects and duplicates** and a **278.23 MB** peak ETL process working set. At profile freeze, the transaction and evaluation relations with indexes occupied **381.85 MB** combined, up from the Phase 3 baseline of **51.86 MB**. The calibration profile computation took **11.15 seconds**.

The export preserves the one-based raw record ordinal. The profile binds the raw SHA-256, calibration dataset, development dataset, and inclusive hour range. A hash identifies the separate feature export in the ETL. PostgreSQL confirmed **zero overlapping source row IDs** between the two windows before calibration. No holdout dataset was exported, loaded, or evaluated. Future partitions should deduplicate by the original raw file hash plus the source row ID, since slice-level hashes differ.

## Frozen calibration profile

Profile ff003e4d-1dbd-432a-abed-a7e179a434d9 uses PostgreSQL numeric continuous interpolation at rank 1 + (n − 1) × p. The minimum group is 1,000, and the IQR multiplier is 2.0. Small groups remain visible but cannot supply an active threshold. A group with zero IQR can supply a valid high-value percentile when sufficiently populated and cannot supply an IQR fence.

| Type | Sample count | P95 | P99 | Q1 | Q3 | IQR | Upper fence |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CASH_IN | 201,752 | 416,141.3555 | 555,702.2646 | 70,635.2125 | 240,129.4950 | 169,494.2825 | 579,118.0600 |
| CASH_OUT | 335,154 | 444,959.7260 | 599,602.3645 | 76,038.5700 | 256,838.0400 | 180,799.4700 | 618,436.9800 |
| DEBIT | 5,916 | 13,577.5850 | 72,553.9420 | 1,678.1375 | 5,957.8275 | 4,279.6900 | 14,517.2075 |
| PAYMENT | 302,295 | 30,445.2710 | 46,843.5200 | 4,103.4400 | 15,356.2050 | 11,252.7650 | 37,861.7350 |
| TRANSFER | 75,659 | 1,688,460.5490 | 2,492,542.3434 | 200,044.3400 | 843,268.0800 | 643,223.7400 | 2,129,715.5600 |

The calibration window had 920,567 senders. Exactly 209 senders appeared twice and zero sender–receiver pairs repeated. This result leaves R05 without a defensible aggregate threshold. Repeated receiver activity is a separate behaviour.

## Fresh calibration commands

```powershell
.venv\Scripts\python.exe -m src.calibration_window
.venv\Scripts\python.exe -m src.calibration_window --export
.venv\Scripts\python.exe etl.py load --paysim --features-only --source data/processed/paysim_calibration_11_48/transactions.csv
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe -m src.audit calibrate --minimum-sample 1000 --multiplier 2.0
```

Skip the export step if the completed export and manifest already exist. A new calibration command freezes a new profile ID and preserves earlier versions. Pass the selected profile ID to the audit command.
