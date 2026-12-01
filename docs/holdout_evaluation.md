# Independent PaySim holdout evaluation

Phase 5 preserved development hours 1–10 and calibration hours 11–48. A streaming raw-file scan measured the planned holdout at hours 49–96. Only feature columns were exported and loaded initially. PostgreSQL verified **zero** overlapping raw source row IDs with either earlier window.

The holdout used the same Phase 4 audit configuration and calibration profile ff003e4d-1dbd-432a-abed-a7e179a434d9. R05 stayed disabled. Both scoring runs used the same immutable risk-v1 configuration. The prediction JSON Lines file and the PostgreSQL scores were fingerprinted before any holdout label values were parsed. The release command reads only label fields of the frozen raw row IDs, verifies the original CSV hash, loads the sidecar into evaluation_labels, verifies one-to-one linkage, and recomputes the frozen prediction fingerprint. Thresholds, scoring weights, and categories were unchanged after release.

| Frozen item | Value |
| --- | --- |
| Holdout dataset | dedae8bc-05ba-5c94-8d23-50faa2923902 |
| Holdout audit | 207fa047-4ffb-4164-87b5-601ca1b46aa8 |
| Holdout score run | 5502124d-8a1b-473d-adcd-fd4619325df9 |
| Evaluation | f7ad87bd-029f-4ed0-8725-bfa5ab7844fb |
| Audit configuration SHA-256 | 5cd98592cce8314a7ce9484fb85021087b16c17f5f0ed26962ff0c7eac4a9503 |
| Scoring configuration SHA-256 | cc35d3dc9d3de6d345d884d4a02f2c96fcbc179b9b59b712375ba6f9803280bd |
| Prediction SHA-256 | 3c35aa33bc84fd101aac27ef437552b43569d8e547f9825b80e436d520936639 |
| Frozen, label release, evaluated (IST) | 03:48:18, 03:49:41, 03:49:46 on Dec 1, 2026 |

All 29,310 transactions were eligible for direct comparison and each linked to one label. There were 572 simulator positives (1.9516%), and the amount of all labelled positive transactions totaled 832,755,676.62 in unspecified currency. CASH_OUT accounted for 286 positives across 6,492 records (4.41%). TRANSFER accounted for 286 across 2,703 (10.58%). The other types had zero simulator positives in this window. Type, hour, risk category, triggered rule, and number-of-rules segments are exported with sample sizes and prevalence.

The holdout audit recorded 15,135 findings on 14,201 distinct transactions. R01 flagged 0, R02 flagged 469, R03 flagged 13,981 with 14,036 leg findings, and R04 flagged 630. R05 evaluated zero transactions. Risk scores were zero for 28,663, 25 for 195, and 40 for 452. Of the zero-score group, 13,554 had only diagnostic findings. The 384 simulator positives in the zero-score category illustrate the remaining detection gap.

## Workload interpretation

The score-40 band contains 452 transactions and 181 positives, covering 80.28% of the simulator-positive amount and 31.64% of positive rows. Expanding to all 647 weighted review triggers adds 195 transactions and seven positives. Including diagnostics expands to 14,201 transactions and 416 positives. That comparison supports routing balance diagnostics separately, with contextual review by type and leg. Whole-score bands are easier to explain than fine ordering within a tied group. Review-capacity figures are planning evidence and require independent confirmation before operational use.

## Reproduce or review

After configuring Phase 2 PostgreSQL and freezing the Phase 4 calibration profile:

```powershell
.venv\Scripts\python.exe etl.py init-db
.venv\Scripts\python.exe -m src.risk create-profile
.venv\Scripts\python.exe -m src.risk score --audit-run 90b6d465-0e3a-4c49-a5dd-465858b43e02 --profile 82236092-57fe-48a9-901d-26d65cf35459
.venv\Scripts\python.exe -m src.holdout
.venv\Scripts\python.exe -m src.holdout --export
.venv\Scripts\python.exe etl.py load --paysim --features-only --source data/processed/paysim_holdout_49_96/transactions.csv
.venv\Scripts\python.exe -m src.audit run --dataset dedae8bc-05ba-5c94-8d23-50faa2923902 --profile ff003e4d-1dbd-432a-abed-a7e179a434d9
```

For a fresh run, use the printed IDs instead of placeholders below. Skip the export for an existing feature file and manifest. The current evaluated holdout is immutable. On this workspace use export and summary to review the existing evaluation.

```powershell
.venv\Scripts\python.exe -m src.risk score --audit-run <holdout-audit-id> --profile <scoring-profile-id>
.venv\Scripts\python.exe -m src.evaluation freeze --score <holdout-scoring-run-id> --development-score <development-scoring-run-id>
.venv\Scripts\python.exe -m src.evaluation release-labels <evaluation-id>
.venv\Scripts\python.exe -m src.evaluation evaluate <evaluation-id>

.venv\Scripts\python.exe -m src.risk summary 5502124d-8a1b-473d-adcd-fd4619325df9
.venv\Scripts\python.exe -m src.evaluation export f7ad87bd-029f-4ed0-8725-bfa5ab7844fb
psql -X -h localhost -p 5432 -U audit_iq_app -d audit_iq -W -v ON_ERROR_STOP=1 -v evaluation_id=f7ad87bd-029f-4ed0-8725-bfa5ab7844fb -f database/verify_risk.sql
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The export command renders the business report, 11 PNG figures and CSV metric tables from persisted evaluation results. Outcome labels stay in evaluation_labels. The eight reporting views expose scores, categories, queue ranking, diagnostic findings, contribution summaries and aggregated evaluation metrics without transaction-level labels.
