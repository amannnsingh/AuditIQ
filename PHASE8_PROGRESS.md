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
