# Audit IQ Power BI workspace

Open the editable report at report/AuditIQ.pbip in Power BI Desktop. This directory contains the generated TMDL model, PBIR report definitions, Power Query, DAX, importable theme, and verification output. The PostgreSQL source is local Audit IQ. No Power BI subscription is required.

Use the [setup guide](../../docs/powerbi_setup.md) for migration, reporting account, refresh, and Save As instructions. The [report guide](../../docs/powerbi_report_guide.md) gives a short walkthrough. The [verification guide](../../docs/powerbi_verification.md) distinguishes PostgreSQL and source checks from Desktop runtime checks.

The refreshed local PBIX is saved under `data/reports/powerbi/AuditIQ.pbix`. The verification guide records Desktop timings, PostgreSQL reconciliation and the location of the captured evidence.

The corrected local Desktop export is `data/reports/powerbi/AuditIQ-Updated.pbix`. The earlier `AuditIQ.pbix` remains the baseline.
