# Power BI setup

Power BI Desktop 2.144.679.0 was detected and launched. The editable project uses PBIP, TMDL and enhanced PBIR. Power BI models tables and relationships so figures can respond to report filters. Streamlit remains the place to ingest, run audits, score transactions, and update investigations.

From the AuditIQ directory in PowerShell:

```powershell
.venv\Scripts\python.exe etl.py check-db
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe dashboards\powerbi\build_report.py
```

Use the existing audit_iq_reporting account in this workspace. On a fresh installation where the role is absent, run `.venv\Scripts\python.exe dashboards\powerbi\setup_reporting_role.py` once from an interactive PowerShell window. Its password prompts are hidden. The reporting role receives CONNECT, public schema USAGE, and SELECT on the approved list only. The app role remains the ETL and workspace writer.

1. In Power BI Desktop, open dashboards/powerbi/report/AuditIQ.pbip. If the installed build requires it, enable the Power BI Project and enhanced report format options under File → Options and settings → Options → Preview features, then restart Desktop. Keep the Report and SemanticModel directories next to the PBIP file.
2. Under Transform data → Manage parameters, verify PgServer is localhost:5432 and PgDatabase is audit_iq. The server remains loopback only.
3. Choose Refresh. In the PostgreSQL Database credential dialog enter audit_iq_reporting and its local password. Keep the credentials in Desktop's local credential store. For a connection failure, check local PostgreSQL service, role grants, and Data source settings.
4. Refresh in Import mode when an audit or investigation changes. Report content reflects the latest imported snapshot.
5. To produce a PBIX, use Power BI Desktop File → Save as → Power BI file (.pbix). Save to a separate local path and retain the PBIP as editable source.

Source JSON schemas and Desktop references are documented by Microsoft. [Power BI Projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview) · [Report folder and PBIR](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report) · [Semantic model folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset)

The refreshed local Desktop export is `data/reports/powerbi/AuditIQ.pbix`. It contains imported reporting data and should stay with the local project evidence.
