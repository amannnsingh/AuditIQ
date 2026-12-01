# Audit IQ Phase 6 recovery

The workspace has no Git repository metadata, so `git status` cannot provide a modified-file list. Recovery used the files, migration history, previous reports, and tests. The ignored `.env` exists. Its contents were left unread in output. The virtual environment reports no broken dependencies.

| Area | Initial recovered state |
| --- | --- |
| Executive Overview | Implemented. Chrome captured a real dashboard. Compact monetary cards were added after the first screenshot. Refresh the screenshot. |
| Data Management | CSV/XLSX, mapping, validation, quarantine, and confirm-load code present. Automatic selection after ingestion has a UUID format mismatch. |
| Audit Configuration | Control and scoring forms are implemented. The isolated end-to-end test hit the same selection issue. |
| Risk and Control Monitoring | Implemented and rendered in Chrome. Per-control denominators currently use the entire selected audit. |
| Investigation Workspace | Case and append-only history implementation present. Verify create, note and status updates after fixing selection. |
| Performance and Evaluation | Frozen holdout strategy metrics, controls, curves and capacity rendered successfully. |
| Reports and Exports | CSV/XLSX and HTML summary code present. Verify download contents and filtered scope end to end. |
| Verification | Earlier Chrome run rendered all seven pages. The recovered test log records 50 tests with two errors involving dataset selection and run isolation. |
| Documentation | Phase 6 guides and README update pending. |

## Next batch

Recovery verified HTTP health 200 on port 64399, PostgreSQL 19.0, migrations 001–009, 1,058,803 transactions and zero cases/events in the main schema. Normalized post-ingestion selection to the same UUID representation as PostgreSQL. Next, rerun the affected tests, then verify all pages and workflow actions.

## Completed recovery batches

- Dataset selection and run isolation fixed. All seven workspace tests passed with live PostgreSQL, including the isolated AppTest path for audit, scoring, case creation, note, status update, reload, and CSV/XLSX export.
- Finished queue export modes, a score-frequency export breakdown, the audit results link, and malformed CSV handling. Final regression and browser verification follow.
- Added all five Phase 6 guides and updated the README with installation, startup, selection, investigation, and security instructions.
- Full regression passed after the recovery changes. All 50 tests ran with zero failures or skips, including the 43 pre-Phase-6 tests. Catalog and reports confirmed dataset and run isolation in PostgreSQL. Final Chrome screenshots and timings are being refreshed.
- Compatibility inspection found that Streamlit 1.52.2 does not accept a per-widget upload limit. Removed that argument. The existing 20 MiB server limit and Python size check remain active. Added AppTest coverage for opening the upload mode.
- Chrome verified all seven pages, switching from Holdout to Development, preservation of the selected dataset on page navigation, and an actual filtered CSV download. Refreshed all seven screenshots. Measured 11.44 s to cold-render the overview, 0.38 s to switch datasets, and 2.92 s to prepare and download a CSV in that browser run.
- Final regression after the upload compatibility fix passed all 50 tests in 10.38 s. PostgreSQL still has the three original datasets and 1,058,803 transactions. The holdout prediction fingerprint matches. No fixture cases or events were written to the main schema.
- Chrome completed staged validation and confirmed ingestion for a two-row CSV and a one-row XLSX using canonical mapping. The browser workflows took 6.40 and 4.35 seconds, respectively, in an isolated schema. Automated tests separately verified noncanonical column mapping, duplicate detection, quarantine, and formula-safe exports.

## Completion checkpoint

Phase 6 is complete. The live preview is at [127.0.0.1:64399](http://127.0.0.1:64399) because port 8501 had a listener. The screenshot set, measured browser timings, and final test log are under `data/reports/application/`. No Phase 6 implementation blocker remains. Git status is unavailable in this workspace because there is no `.git` directory. Await approval before Phase 7, Power BI, or deployment.
