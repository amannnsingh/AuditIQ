# Power BI data model

A semantic model gives business names, filters, and formulas to database data. A one-to-many relationship allows a selection on the unique side to filter matching rows on the fact side. Financial values are evaluated at the grain of the original transaction. Exceptions and risk scores have their own grains.

| Table | Grain and key | Related filter keys |
| --- | --- | --- |
| DimDataset | One dataset, dataset_id | Parent of financial transactions, exceptions, and compatible run scopes |
| DimRunScope | One compatible audit/scoring pair, scope_key | dataset_id. Contains audit and scoring IDs and calibration identity. Audit-only scopes can exist. |
| DimSimulationHour | One observed simulated hour, simulation_hour | Filters transactions, exceptions and risk scores |
| DimTransactionType | One type, transaction_type | Filters transactions, exceptions and risk scores |
| DimTransaction | One globally scoped transaction, transaction_key | Filters transactions, exceptions, risk scores and cases. Key is dataset UUID plus source row ID. |
| DimControl | One rule/version, control_key | Filters exceptions and control execution |
| DimRiskCategory | One scoring category, category | Filters risk scores |
| DimInvestigationStatus | One case status, investigation_status | Filters risk scores and investigation cases |
| DimEvaluationStrategy | One predefined strategy, strategy_key | Disconnected selector for fixed holdout DAX measures |
| FactTransactions | One source row per dataset, transaction_key | Dataset, source identity, type and simulation hour |
| FactAuditExceptions | One finding, audit_run_id + transaction_key + control_key + finding_key | Dataset, transaction, type, hour and control. DAX applies the selected audit identity. |
| FactRiskScores | One immutable score, scope_key + transaction_key | Compatible scope, transaction, type, hour, risk category and case status |
| FactControlExecution | One outcome per audit and rule version, audit_run_id + control_key | Control. DAX applies the selected audit identity. |
| FactInvestigations | One case, case_id | Scoring scope, transaction and status |
| FactInvestigationEvents | One append-only event, event_id | case_id |
| FactEvaluationMetrics | One aggregate per frozen evaluation, family and metric_key | Intentionally disconnected from financial data. DAX reads one compatible aggregate. |

Relationships are single-direction from one to many. No exception or risk relationship filters FactTransactions backwards. Financial totals therefore remain at source-row grain even when a score has multiple findings. The lookup for audit metrics explicitly selects a compatible audit ID. Reporting selects one dataset and one compatible run when needed. Controls publish whole-run coverage, while exception figures can follow type and hour. Evaluation stays outside these filters.

The 15 approved PostgreSQL views back 15 imported tables. DimEvaluationStrategy is a local four-row Power Query. Development and Holdout contribute transaction-level data. Calibration remains in PostgreSQL, with dataset metadata visible here. Financial amounts and balances use a fixed-decimal model type. Thresholds retain their greater decimal precision as numeric values. Simulation hours are integers and do not imply calendar dates. Timestamped run and case records use UTC.

Exact field references and relationships are in dashboards/powerbi/model. M scripts and generated TMDL are editable. Raw evaluation labels are outside the model.
