# Implemented DAX examples

These expressions are copied from the editable Power BI project. Financial rows stay at source transaction grain. Scope measures bind operational metrics to a compatible run. Frozen strategy metrics read the disconnected aggregate table.

## Total Transactions

Counts original transaction rows in the selected financial context. [Source](../../dashboards/powerbi/dax/financial.dax)

```dax
Total Transactions =
COUNTROWS(FactTransactions)
```

## Total Transaction Value

Sums gross recorded amounts at transaction grain. [Source](../../dashboards/powerbi/dax/financial.dax)

```dax
Total Transaction Value =
SUM(FactTransactions[amount])
```

## Average Transaction Amount

Reports the mean amount for selected transaction rows. [Source](../../dashboards/powerbi/dax/financial.dax)

```dax
Average Transaction Amount =
AVERAGE(FactTransactions[amount])
```

## Selected Score Run

Requires one dataset and resolves a compatible selected scoring run. [Source](../../dashboards/powerbi/dax/scope.dax)

```dax
Selected Score Run =
IF(HASONEVALUE(DimDataset[dataset_id]), SELECTEDVALUE(DimRunScope[scoring_run_id]))
```

## Weighted Review Triggers

Counts scored transactions with a weighted review trigger when a run is selected. [Source](../../dashboards/powerbi/dax/risk.dax)

```dax
Weighted Review Triggers =
IF(NOT ISBLANK([Selected Score Run]), COALESCE(CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[review_trigger] = TRUE()), 0))
```

## High-Priority Transactions

Counts High and Critical risk categories in the selected scope. [Source](../../dashboards/powerbi/dax/risk.dax)

```dax
High-Priority Transactions =
IF(NOT ISBLANK([Selected Score Run]), COALESCE(CALCULATE(COUNTROWS(FactRiskScores), FactRiskScores[category] IN {"high", "critical"}), 0))
```

## Review Rate

Divides weighted review triggers by scored transactions. [Source](../../dashboards/powerbi/dax/risk.dax)

```dax
Review Rate =
DIVIDE([Weighted Review Triggers], [Scored Transactions])
```

## Precision

Reads the stored precision for the chosen frozen strategy, defaulting to D with no strategy filter. [Source](../../dashboards/powerbi/dax/frozen_evaluation.dax)

```dax
Precision =
VAR Strategy = IF(ISFILTERED(DimEvaluationStrategy), SELECTEDVALUE(DimEvaluationStrategy[strategy_key]), "D_score_ge_40")
RETURN IF(NOT ISBLANK(Strategy), CALCULATE(SELECTEDVALUE(FactEvaluationMetrics[precision]), FactEvaluationMetrics[family] = "strategy", FactEvaluationMetrics[metric_key] = Strategy))
```

## Recall

Reads the stored fraction of holdout positives captured by the selected frozen strategy. [Source](../../dashboards/powerbi/dax/frozen_evaluation.dax)

```dax
Recall =
VAR Strategy = IF(ISFILTERED(DimEvaluationStrategy), SELECTEDVALUE(DimEvaluationStrategy[strategy_key]), "D_score_ge_40")
RETURN IF(NOT ISBLANK(Strategy), CALCULATE(SELECTEDVALUE(FactEvaluationMetrics[recall]), FactEvaluationMetrics[family] = "strategy", FactEvaluationMetrics[metric_key] = Strategy))
```

## Review Workload

Adds frozen true and false positives to count transactions sent for review. [Source](../../dashboards/powerbi/dax/frozen_evaluation.dax)

```dax
Review Workload =
IF(NOT ISBLANK([True Positives]), [True Positives] + [False Positives])
```
