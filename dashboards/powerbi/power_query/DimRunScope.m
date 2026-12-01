let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_scope"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"dataset_id", type text}, {"audit_run_id", type text}, {"scoring_run_id", type text}, {"scope_key", type text}, {"run_selection", type text}, {"calibration_profile_id", type text}, {"scoring_version", type text}, {"audit_started_utc", type datetime}}, "en-US")
in
    Typed
