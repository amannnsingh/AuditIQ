# Investigation workflow

1. Select a dataset, completed audit, and scoring run.
2. Open Investigation Workspace. Choose High priority for the scored queue or Diagnostics only to review balance findings independently.
3. Filter by source row, sender, receiver, type, simulation hour, score, category, triggered rule, or case status. Select a row from the bounded result page.
4. Inspect the original values, opening and closing balances, evaluated controls, cap adjustments, and structured findings. Expect related source IDs only when the finding recorded them.
5. Enter a reviewer display name, choose a priority, and create a case. Add context through a note.
6. Change status to Under review, Escalated, or Resolved and save. Resolution requires one of the documented categories. Refresh or reopen the same transaction to see the saved case and event history.
7. Use Reports and Exports to filter and download the case event history.

Migration 009 adds investigations and investigation_events. Cases link the dataset, source transaction, audit run, and scoring run. A scoring run and source row have at most one case. A single database transaction updates case state and appends events. The event table rejects UPDATE and DELETE. An optimistic case version prevents overwriting a newer update with an older form. The reviewer name is a local attribution field. Findings and resolutions do not establish fraud.
