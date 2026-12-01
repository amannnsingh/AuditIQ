# Holdout evaluation metrics

The common population is every holdout transaction evaluated by at least one active audit control. All 29,310 transactions met that condition. Each individual active control also evaluated all 29,310, so the common and applicability-conditioned populations coincide here. A disabled control is excluded. Strategy A uses all findings including R03, B uses review findings, C uses score ≥25, and D uses score ≥40.

| Strategy | TP | FP | TN | FN | Precision | Recall | F1 | Accuracy | Specificity | FPR | Review rate | Positive value coverage | Lift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A · All findings | 416 | 13,785 | 14,953 | 156 | 2.93% | 72.73% | 5.63% | 52.44% | 52.03% | 47.97% | 48.45% | 96.20% | 1.50× |
| B · Review only | 188 | 459 | 28,279 | 384 | 29.06% | 32.87% | 30.84% | 97.12% | 98.40% | 1.60% | 2.21% | 82.19% | 14.89× |
| C · Score ≥25 | 188 | 459 | 28,279 | 384 | 29.06% | 32.87% | 30.84% | 97.12% | 98.40% | 1.60% | 2.21% | 82.19% | 14.89× |
| D · Score ≥40 | 181 | 271 | 28,467 | 391 | 40.04% | 31.64% | 35.35% | 97.74% | 99.06% | 0.94% | 1.54% | 80.28% | 20.52× |

| Individual control | Reviewed | TP | FP | TN | FN | Precision | Recall | F1 | Review rate | Lift |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R01 | 0 | 0 | 0 | 28,738 | 572 | Undefined | 0.00% | 0.00% | 0.00% | Undefined |
| R02 | 469 | 181 | 288 | 28,450 | 391 | 38.59% | 31.64% | 34.77% | 1.60% | 19.78× |
| R03 | 13,981 | 286 | 13,695 | 15,043 | 286 | 2.05% | 50.00% | 3.93% | 47.70% | 1.05× |
| R04 | 630 | 188 | 442 | 28,296 | 384 | 29.84% | 32.87% | 31.28% | 2.15% | 15.29× |

TP is a simulator-positive transaction receiving the review trigger. FP is label 0 with a trigger. TN is label 0 without a trigger. FN is a simulator-positive transaction without a trigger. Review and diagnosis can have value beyond the simulator label.

- Precision = TP / (TP + FP). Recall = TP / (TP + FN).
- F1 = 2TP / (2TP + FP + FN). Accuracy = (TP + TN) / N.
- Specificity = TN / (TN + FP). False positive rate = FP / (TN + FP).
- Review rate = (TP + FP) / N. Positive value coverage = sum of positive amounts reviewed / total positive amount.
- Lift = precision / simulator-positive prevalence, with prevalence = positives / N. A zero denominator is undefined and appears as null in JSON.

## Ranking and ties

Average Precision is **0.14337** against a baseline prevalence of **0.01952**. ROC-AUC is **0.65733**. Average Precision uses the sum of changes in recall times precision at each distinct score threshold. ROC-AUC uses the trapezoidal area over the grouped thresholds and is undefined without both label classes.

| Capacity | K | TP | Precision | Recall | Lift | Possible TP within boundary tie |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Top 100 | 100 | 96 | 96.00% | 16.78% | 49.19× | 0–100 |
| Top 500 | 500 | 187 | 37.40% | 32.69% | 19.16× | 181–188 |
| Top 1,000 | 1,000 | 189 | 18.90% | 33.04% | 9.68× | 188–541 |
| Top 1% | 294 | 172 | 58.50% | 30.07% | 29.98× | 23–181 |
| Top 5% | 1,466 | 254 | 17.33% | 44.41% | 8.88× | 188–572 |

Rank by descending score, then ascending source row ID in C collation. The secondary key uses no labels but can reflect simulation file order. Percentage capacities round up. The boundary ranges keep earlier score bands fixed and calculate the fewest and most positives possible if the remaining places are taken from the equal-score group. The top-100 observation is particularly sensitive to ties.
