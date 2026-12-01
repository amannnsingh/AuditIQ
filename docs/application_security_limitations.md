# Application security and limitations

Audit IQ is a local, single-user portfolio application. It listens on loopback. Reviewer names are self-entered and the database event history records those names. The application provides no login, reviewer identity verification, or organization-level access controls.

Keep database credentials only in the ignored .env file or the process environment. PostgreSQL queries use bound values and fixed query options for sorting and filtering. User-visible connection errors show a troubleshooting message. The app has no route for viewing simulator labels at transaction level.

Uploaded files are staged under generated safe filenames in automatically cleaned temporary directories. The application checks size, format, headers, row count, and mapped fields. XLSX uploads are limited to the first sheet and 100 MiB of total declared decompressed content. Invalid records are quarantined through the ETL. Treat local ETL reports as potentially sensitive because they can contain the raw rejected fields.

CSV and XLSX exports prefix spreadsheet formula-like text with an apostrophe. XLSX includes provenance in a separate sheet. HTML summaries escape all data values. Scope metadata identifies datasets, run IDs, version, filters and generation timestamp. Amounts for PaySim are unspecified and represent simulator values.

For a local view-only session set `$env:AUDITIQ_READ_ONLY = '1'` before launching. This disables application write controls. It does not alter the database role or turn the app into a secure public service. A shared demo would require a database read-only role or isolated temporary datasets, authentication, and separate operational review. This phase includes no public deployment.
