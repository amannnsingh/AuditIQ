# Project context

Audit IQ uses PostgreSQL, Python and Streamlit for local financial audit analytics. Phases 1–6 are complete. PostgreSQL holds 1,058,803 simulated PaySim transactions across Development (108,717), Calibration (920,776) and Holdout (29,310). The local Streamlit workspace runs audits, scoring and investigations. Phase 7 adds read-only Power BI analytics.

Use PostgreSQL 19.0 on loopback and the existing project environment. The frozen calibration profile is ff003e4d-1dbd-432a-abed-a7e179a434d9. Frozen evaluation f7ad87bd-029f-4ed0-8725-bfa5ab7844fb uses prediction fingerprint 3c35aa33bc84fd101aac27ef437552b43569d8e547f9825b80e436d520936639. Amounts have unspecified currency and steps are simulation hours. The Phase 6 baseline had 50 passing tests.

Phase 7 acceptance is complete. The editable Power BI source includes 70 measures (four presentation-only colors), 66 visuals, 16 tables and 21 relationships. The earlier refreshed PBIX is retained as a verified baseline. See [Phase 7 progress](PHASE7_PROGRESS.md).

The corrected local Desktop export is `data/reports/powerbi/AuditIQ-Updated.pbix`. The earlier `AuditIQ.pbix` remains the baseline.

Phase 8B published the reviewed source to [AuditIQ](https://github.com/amannnsingh/AuditIQ). Original project materials are MIT licensed. Imported PBIX files, PaySim rows and operational outputs remain local.

Phase 8C runs a separate, read-only [public demo](https://auditiq-amannnsingh.streamlit.app/) from the attributed aggregate bundle. The local PostgreSQL workspace remains independent.

The six-page public demo passed live acceptance. Investigation selections are illustrative and session-only. The public aggregate bundle and frozen fingerprint were preserved.

Phase 8D published a [Power BI showcase](showcase/powerbi/README.md) and added it to the live About page. It uses five cropped or redacted Desktop screenshots and documents ten implemented DAX measures. The editable PBIP remains public, and the imported PBIX remains local.
