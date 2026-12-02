# Phase 8A progress

- Recovered the Phase 1–7 baseline and Phase 7 verification checkpoint. Phase 8A covers local repository preparation only.
- Initialized local Git on main and tightened exclusions before any staging. Preserved imported Power BI files and original screenshot evidence. Copied two reviewed aggregate-only screenshots to docs/screenshots.
- Classified repository files, measured local storage and identified retained redundant outputs. Documented security findings and replaced the example password with a placeholder.
- Documented PaySim provenance, license boundaries and conservative publication exclusions. Reviewed dependency groups and free deployment feasibility.
- Prepared the GitHub README with verified metrics, limitations, setup, architecture and aggregate screenshots. Added the publication checklist.
- Regression passed all 57 tests in 23.248 seconds. Verified 1,058,803 PostgreSQL transactions and the stored frozen prediction fingerprint. Power BI Desktop was not relaunched.
- Reviewed all 257 candidate paths before staging. No raw records, labels, imported binaries, credentials, caches or notebook outputs were eligible. Checked README links, ignored-path behavior and dependency consistency. Local main remains unstaged with no commits or remotes.

Phase 8A local preparation is complete. Publication, source-code licensing, and Phase 8B await separate approval.

## Phase 8B publication

- Owner approved public publication to a new repository named AuditIQ and approved MIT licensing for original project materials.
- Rechecked the 257 Phase 8A candidates against the saved inventory. The candidate scan found no credential signatures or personal paths. The five notebooks had no cell outputs. Editable Power BI queries use PostgreSQL rather than local snapshot paths. Both reviewed aggregate screenshots have no EXIF or embedded text metadata.
- The existing repository is on main with an empty index and no remote. The configured Git identity is not a GitHub noreply address. Use a GitHub noreply address for this public commit to avoid publishing private contact information.
- Added the standard MIT license using the confirmed owner name and 2026. Documented the project and dataset license boundaries.
- Final workstation regression passed 57 tests in 22.031 seconds. Read-only PostgreSQL checks confirmed 1,058,803 transactions and the frozen fingerprint.
- Reviewed and staged the 257 approved candidates plus LICENSE. The staged scan passed for 258 paths and 1,080,618 blob bytes at this checkpoint. Git's staged whitespace check passed.
- Installed checksum-verified portable GitHub CLI 2.106.0 in ignored local reports storage. Auth status requires the owner to complete the browser sign-in. Initial commit, remote creation and push are pending authentication so the commit can use the verified account's noreply identity.
- Verified GitHub browser authentication for the intended owner account. GitHub returned 404 for AuditIQ before creation. The initial commit uses the account's GitHub noreply address.
- Rechecked all 258 index entries and staged blob contents before committing. The final scan found no excluded paths, credential patterns, user home paths, notebook outputs or image EXIF. Git's staged whitespace check passed.
- Published the initial release to [AuditIQ](https://github.com/amannnsingh/AuditIQ) on main at `8344ed45f22534cbe84ff3aac7bce908ffd5be71`. GitHub reported Public visibility, the approved description, all 12 topics and MIT detection. The remote tree matched all 258 reviewed paths. GitHub rendered the README and both images, and public image downloads matched the approved screenshot bytes.

Phase 8B publication is complete. Phase 8C and deployment await approval.

## Phase 8C public Streamlit demo

- Recovered the verified local and GitHub checkpoints. Confirmed Community Cloud free hosting, public GitHub defaults, Python 3.12, entrypoint-local dependency and configuration precedence, resource limits and 12-hour hibernation. Kaggle's official PaySim metadata identifies CC BY-SA 4.0.
- Created the standalone entrypoint directory, hosting configuration and minimal runtime dependency list. Added an explicit read-only, scope-pinned PostgreSQL aggregate exporter.
- Implemented the read-only Streamlit experience with cohort-specific financial and audit views, fixed Holdout strategy comparison, confusion matrix, ranking summaries and provenance.
- Exported 16,259 bytes of attributed aggregate data via a read-only PostgreSQL transaction. Counts and values reconciled across breakdowns, controls matched finding totals, and the frozen fingerprint and evaluation cohort matched.
- Passed both standalone demo tests, including cohort switching and frozen evaluation isolation. Added local and Community Cloud setup instructions and documented CC BY-SA 4.0 terms for the aggregate bundle.
- Published the standalone demo on GitHub main at 24591497768f064d96fe7e15b7b741870dafc871. Community Cloud reached its sign-in screen and requires the owner to complete sign-in and any terms before app creation.
- Signed into Community Cloud, selected Python 3.12, left Secrets empty and submitted the public demo deployment. The chosen subdomain was auditiq-amannnsingh after auditiq was unavailable. Build initially showed in progress.
- Verified [the live demo](https://auditiq-amannnsingh.streamlit.app/) on Community Cloud. Cloud logs showed Python 3.12.16 and dependency installation from public_demo/requirements.txt. The financial overview rendered Holdout and switched to Development, and the fixed Holdout evaluation retained 40.04% precision, 31.64% recall, 35.35% F1 and 20.52× lift. Risk and controls and Methodology also rendered.
- Final tests passed 57 local application tests in 21.979 seconds and two public demo tests in 1.810 seconds. Published the live link and documented free-tier hibernation.

Phase 8C is complete. The local PostgreSQL application remains separate.

### Six-page acceptance recovery

| Task | Recovered status | Evidence or gap |
| --- | --- | --- |
| 8C.1 Free hosting | COMPLETE | Free Community Cloud deployment and Python 3.12 confirmed. |
| 8C.2 Architecture | COMPLETE | Isolated Python entrypoint, two pins, no runtime database. |
| 8C.3 Data | COMPLETE | Reconciled 16,259-byte CC BY-SA aggregate bundle and frozen fingerprint. |
| 8C.4 Executive Overview | PARTIAL | Existing financial content verified, dedicated page pending. |
| 8C.5 Audit Controls | PARTIAL | Verified execution summary is shared with risk. |
| 8C.6 Risk Monitoring | PARTIAL | Verified category chart is shared with controls. |
| 8C.7 Investigation Demo | PENDING | No illustrative workflow. |
| 8C.8 Performance and Evaluation | PARTIAL | Frozen evaluation rendered, dedicated page pending. |
| 8C.9 About the Project | PARTIAL | Existing methodology and attribution tab. |
| 8C.10 UI and security | PARTIAL | Prior four tabs verified, six-page acceptance pending. |
| 8C.11 Local testing | PARTIAL | 57 regression and two prior demo tests passed. New navigation and walkthrough need coverage. |
| 8C.12 GitHub update | PARTIAL | Existing four-tab release published at 9c3562b. |
| 8C.13 Cloud deployment | PARTIAL | Existing URL is live, final six-page revision pending. |
| 8C.14 Public acceptance | PARTIAL | Four-tab live evidence exists. |
| 8C.15 Documentation | PARTIAL | URL and instructions exist, acceptance needs the six-page checkpoint. |
- 8C.4–8C.9: Implemented six actual Streamlit pages using top navigation. Reused existing aggregates; separated audit and risk, added derived review KPIs, and added three fictional guided scenarios with no persistence.
- 8C.10–8C.11: Passed four demo tests with DB variables unset. Checked the aggregate field allowlist, review-strategy reconciliation and fictional case flow. Local source, tests, dependencies and aggregate bundle are unchanged. Existing 57-test regression evidence remains applicable to the unchanged local application.
- 8C.12: Published the five-file reviewed demo update at 25a671fb616d2694f5bdad7a1600eee050d6be31. Community Cloud is restarting the existing deployment.
- Live PostgreSQL read-only checks reconfirmed 1,058,803 transactions and the frozen fingerprint. Cloud logs confirmed the update was pulled. Restarted the app after the viewer remained on its loading screen.
- 8C.13–8C.14 COMPLETE. The existing [public deployment](https://auditiq-amannnsingh.streamlit.app/) served all six routes after one reboot. Executive changed from 29,310 Holdout to 108,717 Development transactions. Audit rendered the five-control execution table with R05 disabled in Holdout. Risk showed 647 weighted triggers and 452 high-priority transactions. The fictional investigation changed its evidence prompt. Evaluation retained Strategy D's frozen results and switched to Strategy A with 14,201 reviewed. About showed dataset attribution and provenance.
- 8C.15 COMPLETE. Updated the README, context and next steps. Final scope consists of the six public pages and documentation. The local application and aggregate bundle were preserved.

## Phase 8D Power BI showcase

- Read the verified Phase 7–8C handoff and inspected the editable model and local 35,276,955-byte PBIX. Reviewed the existing screenshot pixels and identified mislabeled or duplicated captures. Public copies will exclude detailed rows and account IDs.
- Captured the genuine Risk and Control page using the existing open PBIX without refreshing or saving changes. Prepared separate metadata-free crops for Executive, Risk, Investigation, combined filters and frozen evaluation. Withheld all row-level table contents and account rankings from the showcase.
- Created the public report tour, redaction ledger, ten source-exact DAX examples and two-minute recruiter script with recording storyboard.
- Added the static Power BI section to About the Project. The public app keeps its existing six routes and dependency list.
- Local acceptance passed: 4 existing demo tests, three showcase images rendered by AppTest, five JPEG metadata checks and all showcase relative links. Verified the model, aggregate bundle and local application files were unchanged and the PBIX remains ignored.
- Published the reviewed showcase at 2b0a0da. Verified five remote image hashes and confirmed the remote tree excludes the local PBIX, data files and credentials.
- Verified Community Cloud pulled the showcase. The live About page rendered the three Power BI images and links. All five other public routes still rendered. Phase 8D is complete. No report, model, frozen evaluation or local application changes were needed.
