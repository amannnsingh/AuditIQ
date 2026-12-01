# Running the Audit IQ audit engine

The engine reads canonical transaction fields from clean_transactions, selects the configured rules, and saves separate rule results and explainable findings. The previous ETL and EDA commands continue to work. The audit engine has no evaluation label query.

## Reproduce the verified run

These commands assume the existing Audit IQ PostgreSQL connection from Phase 2.

```powershell
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe -m src.audit datasets
.venv\Scripts\python.exe -m src.audit rules
.venv\Scripts\python.exe -m src.audit run --profile ff003e4d-1dbd-432a-abed-a7e179a434d9
.venv\Scripts\python.exe -m src.audit summary 90b6d465-0e3a-4c49-a5dd-465858b43e02
.venv\Scripts\python.exe -m src.audit export 90b6d465-0e3a-4c49-a5dd-465858b43e02 data/reports/audit/development_export.csv
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Without --dataset the engine selects the development dataset by the original working file hash. A repeat audit creates a new historical run ID. To verify the original stored run against an independent implementation, use the installed psql executable:

```powershell
psql -X -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -v ON_ERROR_STOP=1 -v run_id=90b6d465-0e3a-4c49-a5dd-465858b43e02 -f database/verify_audit.sql
```

For a fresh setup, create the profile using the [calibration commands](calibration_strategy.md), then pass the new profile ID. Use --rules R02 R04 to select those controls. Supply --config followed by a JSON file to override rule parameters. For example:

```json
{
  "R02": {"fixed_thresholds": {"PAYMENT": "45000"}},
  "R03": {"tolerance": "0.05"},
  "R04": {"multiplier": "2.5"}
}
```

Use decimal strings for monetary overrides. Fixed type thresholds apply in the supplied dataset's units. For a mixed-currency file, use currency-specific datasets or select a calibration profile that matches the audited currency.

## Interpret the report

Each run writes summary.json, report.md, and exceptions.csv beneath data/reports/audit/<run_id>/. A corresponding database record preserves the selected rule versions, parameters, and calibration ID. A rule result reports eligible, evaluated, and flagged transaction counts. Passed equals evaluated minus flagged. A rule can be fully applicable, partially applicable, not applicable, disabled, or in error. Disabled controls contribute no evaluated or not-applicable rows. Report rates use the rule's evaluated rows. A run-level count uses unique transaction IDs across controls.

Rule exception counts can exceed flagged transaction counts because one transaction can produce multiple findings. R03 separately reports eligible and flagged legs. The output distinguishes all diagnostic records from the subset of transactions with only diagnostic records. Reported findings describe review triggers and reconciliation observations.

The run's initial identity is committed separately. Results and findings are stored together; errors roll back the findings before the run is marked failed. A failed report identifies the error stage when it is associated with a control. The development run completed in 12.99 seconds and reached about 314 MB of client process peak working set. The measurement includes the client interpreter and database driver and excludes the PostgreSQL server process.
