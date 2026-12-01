# Phase 5 performance benchmark

Measurements use the local Windows workspace and dedicated PostgreSQL 19.0 database. Memory values are peak client-process working sets. They do not measure PostgreSQL server memory. Times are elapsed seconds, rounded for display.

## Planning and measured execution

The streaming scan counted 29,310 holdout rows and 2,198,019 bytes of raw row text. Before loading, the estimates were 2.53 MB for the feature CSV, 14.66 MB for PostgreSQL transaction storage, 148.87 MB of peak ETL client memory, and about 7 seconds for feature ingestion. The drive had 19.22 GB free. Calibration and development were preserved.

| Operation | Elapsed seconds | Peak client MB |
| --- | ---: | ---: |
| Original CSV scan and holdout plan | 6.96 | 71.53 |
| Holdout feature export | 7.42 | 73.23 |
| PostgreSQL holdout feature load | 4.68 | 101.25 |
| Holdout audit execution | 2.42 | 150.21 |
| Development risk scoring | 27.21 | 345.04 |
| Holdout risk scoring | 6.63 | 155.75 |
| Verified holdout label release | 11.72 | 109.63 |
| Evaluation and metric persistence | 3.36 | 127.37 |
| Chart and report export | 2.32 | 144.51 |

The actual holdout feature CSV was 2,315,367 bytes. PostgreSQL accepted all 29,310 rows with zero rejects and duplicates. By design, the loaded feature dataset retained an empty evaluation relation until the separate frozen release.

## Database storage

Database size rose from **429,029,919** to **534,575,647 bytes** across Phase 5, an increase of **105,545,728 bytes**. This includes development scoring and holdout work.

| Relation, including its indexes | Before bytes | After bytes | Increase bytes |
| --- | ---: | ---: | ---: |
| transactions | 367,550,464 | 377,118,720 | 9,568,256 |
| evaluation_labels | 14,303,232 | 17,489,920 | 3,186,688 |
| audit_exceptions | 36,806,656 | 45,858,816 | 9,052,160 |
| risk_scores | 0 | 83,337,216 | 83,337,216 |
| evaluation_metrics | 0 | 147,456 | 147,456 |

Sizes are PostgreSQL relation and database measurements. Other catalog, index, and table effects explain the difference from the sum of selected relation increases. WAL and client export files are outside pg_database_size. The feature scanner streams the raw CSV. Audit replay retains the selected dataset and rule coverage in memory, so larger evaluation windows would need separate benchmarking.
