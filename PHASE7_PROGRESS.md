# Phase 7 progress

- 7A complete for authoring. PostgreSQL migration 010 applied. Fifteen approved BI views, 16 model tables, one-way relationships, Import Power Query and 66 DAX measures generated. SQL reconciled both cohorts and found no holdout hour gaps.
- 7B editable PBIP and three PBIR pages generated. Desktop installed and launched, version 2.144.679.0. Testing with a private snapshot of the approved views so role provisioning remains separate.
- 7B compatibility repaired for Desktop June 2025 (2.144.679.0). The generator and both project bindings now select the official `definitionProperties/1.0.0` contract. Version 4.0 and the relative local dataset reference are unchanged. Both projects passed 75 Microsoft JSON schema checks with zero errors. The 66 visuals, 66 DAX measures, 16 tables and 21 relationships were preserved.
- 7C PostgreSQL verified. The existing reporting role reads all 15 approved views and cannot write to them or read raw labels. Both finance and risk cohorts reconciled, all holdout hours are present, and the frozen fingerprint matched. No account was recreated.
- Recovery regression passed all 56 tests in 26.73 seconds, including reporting-role checks. The targeted source test also passed an explicit guard for the June 2025 byPath binding.
- Desktop acceptance on 1 December 2026. Operator completed the enhanced PBIR restart and PostgreSQL refresh. All three pages rendered. DAX reconciled both cohorts and frozen strategy D. Transfer slicing, transaction cross-filtering, drill-through and page-tab navigation worked.
- Desktop saved the local imported PBIX. Archive integrity passed and three report pages were present. The editable PostgreSQL PBIP is retained. Ten Desktop screenshots are in the local verification directory.
- Final suite with PostgreSQL access passed all 56 tests in 22.869 seconds.

## Acceptance recovery

- Saved conditional formatting on Risk category (monitoring), Transaction investigation queue, Recorded balances and score evidence, and Investigation status and event history. Added Risk Cell Color, Risk Cell Text Color, Risk Chart Color and Case Status Color. The editable PBIP now has 70 measures, 66 visuals, 16 tables and 21 relationships. The prior PBIX remains the verified baseline.
- Microsoft schema validation passed 75 files with zero errors. Live PostgreSQL rechecked all 15 reporting views, both reporting cohorts, role permissions and the frozen prediction fingerprint.
- Desktop DAX Query View verified strategy D isolation from dataset, type, hour, sender and risk category in 865.4 ms. Strategy A independently changed workload to 14,201. Holdout Transfer at hour 94 returned 869 transactions and 41 review triggers, matching SQL. A Development scoring run under Holdout left the review result blank while preserving Holdout finance. An empty hour returned blank finance and zero review triggers. Screenshots are in `data/reports/powerbi/verification/closure`.
- The updated PBIP opens in Desktop. A refresh stalled with “Attempted to read past the end of the stream.” The earlier PBIX and ten screenshots are preserved. Color rendering, updated PBIX export and remaining UI interaction checks are still open.

- The retry loaded PostgreSQL data and restored the expected Holdout cards. A follow-up capture showed the Risk category chart colors, but the Investigation queue was blank. The saved source now returns blank colors outside real fact rows and selects the case or score status from the visual's grouping context. A clean Desktop reopen is being used to verify the correction.

## Desktop crash diagnosis and regression

Windows Application Error event 1000 recorded Power BI Desktop 2.144.679.0 faulting in `Microsoft.Mashup.Client.UI.ni.dll` (2.144.132.0), code `0x80131623`, at 23:21:02 local time. This identifies the Desktop Power Query crash during the interrupted import. The event does not identify the underlying connector fault or explain the separate investigation queue rendering symptom. The earlier successful retry and baseline PBIX remain valid.

The full local PostgreSQL regression run passed 57 tests in 25.854 seconds, with no failures or skips. The new test checks the four formatting measures and their visual bindings.

- Clean Desktop recovery succeeded. The PostgreSQL import was still active at 44.6 seconds and complete by 56.4 seconds. The corrected investigation queue and evidence rendered. High was orange, Medium amber, and No review trigger and No case grey. The underlying reason for the original blank queue was not independently isolated.
- Saved `data/reports/powerbi/AuditIQ-Updated.pbix` (35,276,955 bytes). ZIP integrity passed, with the imported model, all three pages, 66 visuals, and all four formatting bindings. Baseline PBIX retained.
- Verified the corrected PBIX with the hour slicer, empty-result handling, clearing to Holdout, Transfer plus hour 94 (869 transactions and 41 triggers), and toggling amount sort order. Dedicated back action, data-point tooltips, and the remaining investigation slicers still need acceptance.

- Lightweight acceptance: reused the open imported PBIX. Drill-through opened the selected transaction and its evidence. Returning via the Executive tab retained Transfer and hour 94 (869 transactions, 41 review triggers). There is no dedicated Back button in the saved report.
- Data-point tooltip verified on Executive Transfer at hour 94. It displayed 513,096,304.00, exactly matching PostgreSQL. Screenshot: 	ransfer-data-point-tooltip.jpg.
- Existing Desktop evidence covers frozen filter isolation and strategy selection. PBIP/PBIX comparison matched all 72 report JSON paths, three page definitions, 66 visual IDs/types and four color bindings. Desktop export adds schema/projection metadata, default filter cards and an empty risk-slicer object.
- Triggered control set slicer accepted the drilled transaction's matching stored combination and retained its queue/evidence row. The slicer operates on combinations.
- Case status slicer verified in the drilled scope: Resolved emptied the queue and balance tables. No case restored the matching row. The findings table remained in audit scope.
- Risk score verified: selected score 40 alongside the matching control set and No case in the drilled scope. One matching row and its score evidence remained. High and Medium risk-category choices were exercised in the earlier color acceptance.
- Transaction key search verified via the slicer's More options > Search. A prefix returned the drilled key, and selecting that result retained the expected row.
- Sender account search verified using More options > Search. A nonmatching prefix returned no options, a matching prefix returned the sender, and selecting it retained the expected row. Screenshot: sender-search.jpg.
- Cleared Transfer and hour 94 via the native clear controls. Executive restored the Holdout cards (29K transactions, 4.28bn value, 647 triggers, 2.21%). Screenshot: holdout-baseline-restored.jpg.

- Phase 7 acceptance complete. One imported Desktop instance verified the remaining slicers, search, tooltip and tab return, then restored Holdout. All 72 report definitions matched after accounting for documented Desktop serialization differences. Frozen evidence and baseline PBIX preserved. See the verification report for the evidence and limitations.
