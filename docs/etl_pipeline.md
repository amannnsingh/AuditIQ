# Phase 2 ETL pipeline

Audit IQ accepts a UTF-8 CSV or the first sheet of an XLSX upload. For PaySim, it uses the original Phase 1 working transaction file and the paired evaluation CSV. PaySim simulation hours remain integers and the currency stays unspecified.

## Local setup and commands

From the project root in PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe etl.py validate
```

If PostgreSQL is missing, download the Windows installer from the PostgreSQL site. Select PostgreSQL Server, Command Line Tools, and optionally pgAdmin 4. Use port 5432 for the commands below, set a local administrator password, and finish the setup. Stack Builder is optional. Open a new PowerShell session after making the installed bin directory available on PATH, or invoke its psql.exe by full path. [Official PostgreSQL Windows download](https://www.postgresql.org/download/windows/)

For a fresh local setup, run the following in your own interactive PowerShell terminal. Enter the password for the local PostgreSQL administrator at the hidden prompt. The script generates the password for a new application role and writes it to the ignored `.env` file. The application role can connect to the project database, create its schema objects, and create isolated test schemas. If you use this setup, continue at the connection and migration commands below.

```powershell
.venv\Scripts\python.exe setup_local_postgres.py
```

Check the service and open an administrative psql session:

```powershell
Get-Service 'postgresql*'
pg_isready -h localhost -p 5432
psql -h localhost -p 5432 -U postgres -d postgres -W
```

Run these commands once inside psql. The password prompt keeps the secret out of the SQL text.

```sql
CREATE ROLE audit_iq_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
\password audit_iq_app
CREATE DATABASE audit_iq OWNER audit_iq_app;
\q
```

For manual setup, create a local .env from .env.example and fill in DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD. Environment variables override the file. Keep the file local. Then connect, initialize, load and check the results:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Edit .env in VS Code before continuing.
.venv\Scripts\python.exe etl.py check-db
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe etl.py load
psql -X -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -v ON_ERROR_STOP=1 -f database/verify_integration.sql
.venv\Scripts\python.exe etl.py load
psql -X -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -v ON_ERROR_STOP=1 -f database/verify_integration.sql
.venv\Scripts\python.exe -m unittest discover -s tests -v
psql -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -c "SELECT * FROM etl_run_summary ORDER BY started_at DESC LIMIT 5;"
psql -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -f database/analysis.sql
```

A second load of the same files should report skipped, with zero inserts. Compare the two fingerprints per dataset and relation in the verification output. They include all row values and PostgreSQL row versions, so a same-value update also changes the fingerprint. Database tests use a temporary schema owned by the configured role and remove it afterward. Configure access to the dedicated Audit IQ database for those tests.

## Upload mappings

The minimum source information is amount, transaction type, sender ID, and receiver ID. An upload with these four canonical headers can be used directly. Supply a mapping JSON to rename source headers or include optional columns. Each key is a canonical name, and each value is a source header. For example:

```json
{
  "transaction_type": "Category",
  "amount": "Payment amount",
  "sender_id": "Debit account",
  "receiver_id": "Credit account",
  "source_row_id": "Import record ID",
  "currency": "Currency",
  "sender_opening_balance": "Opening balance"
}
```

```powershell
.venv\Scripts\python.exe etl.py validate --source .\transactions.xlsx --mapping .\mapping.json --allowed-type PAYMENT --allowed-type TRANSFER
.venv\Scripts\python.exe etl.py load --source .\transactions.xlsx --mapping .\mapping.json --allowed-type PAYMENT --allowed-type TRANSFER
```

Explicitly map simulation_hour, currency, or any balances when supplied. Store Excel account and source identifiers as text to preserve leading zeros and avoid spreadsheet numeric rounding. XLSX formula cells in mapped fields are quarantined, and only the first sheet is read. The PaySim mapping is built in and applies the publisher's transaction categories.

## Workflow and counts

1. **Extract.** Hash the input bytes with SHA-256 and read records in file order. A file hash identifies a dataset and yields a stable UUID. A supplied source row ID remains unchanged. Otherwise, the pipeline assigns the one-based data-record position.
2. **Validate and transform.** Convert numbers to exact Decimal values, map the selected fields, and collect per-record issues. Required-field failures and exact source duplicates go to quarantine. Source and label files stay intact.
3. **Load.** Register the attempt, lock the dataset row, and send rows in batches to PostgreSQL inside one transaction. Matching prior loads skip inserts. Changing mapping, category policy, or sidecar for an already loaded file hash requires an explicit future revision policy. A corrected failed attempt can be retried.
4. **Verify.** Check the source hashes again and reconcile database counts, quarantine rows, and evaluation links before commit. A failed attempt rolls back transaction rows, issues and evaluation labels together. The run record persists separately so a normal rollback can be marked failed. An interrupted process can leave a running attempt with no committed data from that attempt.
5. **Report.** Every started pipeline run writes summary.json, data_quality.md, and quarantine.jsonl under data/reports/<run_id>/. Quarantine contains raw input and is intended for local review. The offline validate command performs checks without connecting to PostgreSQL.

Input rows equal valid plus rejected plus duplicate rows. Valid rows equal inserted plus skipped rows. Skipped rows are valid rows without inserts for the current attempt, including validation-only runs, retries of successful loads, and rolled-back runs. Failed runs report counts classified before the failure. A repeated load reports the previous run's classification counts. The evaluation counts reconcile against either accepted or quarantined identities and stay outside standard transaction views.

## Time-window planning

```powershell
.venv\Scripts\python.exe paysim_window.py --start 1 --end 24
.venv\Scripts\python.exe paysim_window.py --start 1 --end 48
```

Planning counts the original CSV without creating a new dataset. Hours 1–24 contain 574,255 rows. Hours 1–48 contain 1,029,493 rows. Both ranges contain all requested hours. DuckDB uses the configured 2 GB engine memory setting and can spill to disk. Python validation sends bounded row batches, with memory for source IDs, exact-record fingerprints, and sidecar links growing with row count. The 48-hour window has about 9.5 times the records of the 10-hour baseline.

Add --write only after reviewing the plan. The window is exported to its own directory and includes every transaction within the inclusive hour range. For example:

```powershell
.venv\Scripts\python.exe paysim_window.py --start 1 --end 48 --write
.venv\Scripts\python.exe etl.py validate --paysim --source data/processed/paysim_hours_1_48/working_transactions.csv --labels data/processed/paysim_hours_1_48/working_evaluation_labels.csv
```

The existing 108,717-row file covers 10 simulation hours. Use a longer contiguous window for a complete 24-hour evaluation.
