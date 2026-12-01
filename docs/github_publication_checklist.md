# GitHub publication checklist

- [x] Initialize a local repository and inspect the candidate list with `git ls-files --others --exclude-standard`.
- [x] Exclude credentials, raw data, labels, exports, imported PBIX, caches and verification artifacts.
- [x] Retain editable PBIP/TMDL, Python, SQL, migrations, tests, configuration examples, data acquisition instructions and selected aggregate screenshots.
- [x] Owner approved MIT licensing for original project materials and a public repository named AuditIQ.
- [ ] Confirm Kaggle metadata for the exact PaySim release before publishing any derived dataset. Keep acquisition instructions in the repository.
- [x] Immediately before staging, rerun eligibility and secret scans. Review the staged list and diff with `git diff --cached --name-only` and `git diff --cached --check`. Confirm no credentials, local paths, copied binaries, raw rows or private evidence remain.
- [ ] Complete browser authentication, establish a non-private Git identity for the commit, and verify audit scope before push.
- [ ] Publish only after approval. Keep the full application local and require separate approval for any read-only demo deployment.
