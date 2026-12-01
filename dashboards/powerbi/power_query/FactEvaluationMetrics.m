let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_evaluation"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"evaluation_run_id", type text}, {"evaluation_dataset_id", type text}, {"family", type text}, {"metric_key", type text}, {"prediction_fingerprint", type text}, {"tp", Int64.Type}, {"fp", Int64.Type}, {"tn", Int64.Type}, {"fn", Int64.Type}, {"precision", type number}, {"recall", type number}, {"f1", type number}, {"specificity", type number}, {"false_positive_rate", type number}, {"lift", type number}, {"review_rate", type number}, {"value_coverage", type number}, {"average_precision", type number}, {"roc_auc", type number}}, "en-US")
in
    Typed
