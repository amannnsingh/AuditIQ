# GitHub publication checklist

- [x] Initialize a local repository and inspect the candidate list with `git ls-files --others --exclude-standard`.
- [x] Exclude credentials, raw data, labels, exports, imported PBIX, caches and verification artifacts.
- [x] Retain editable PBIP/TMDL, Python, SQL, migrations, tests, configuration examples, data acquisition instructions and selected aggregate screenshots.
- [x] Owner approved MIT licensing for original project materials and a public repository named AuditIQ.
- [ ] Confirm Kaggle metadata for the exact PaySim release before publishing any derived dataset. Keep acquisition instructions in the repository.
- [x] Immediately before staging, rerun eligibility and secret scans. Review the staged list and diff with `git diff --cached --name-only` and `git diff --cached --check`. Confirm no credentials, local paths, copied binaries, raw rows or private evidence remain.
- [x] Completed browser authentication and used the authenticated account's GitHub noreply identity for the public commits.
- [x] Published [AuditIQ](https://github.com/amannnsingh/AuditIQ) after approval. Verified public access, README rendering, both screenshots, MIT, description, topics and the 258-path remote tree.
- [ ] Obtain separate approval before any deployment.
