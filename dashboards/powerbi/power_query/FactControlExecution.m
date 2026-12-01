let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_control_execution"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"audit_run_id", type text}, {"control_key", type text}, {"execution_status", type text}, {"eligible", Int64.Type}, {"evaluated", Int64.Type}, {"flagged", Int64.Type}, {"not_applicable", Int64.Type}, {"exception_count", Int64.Type}, {"duration_seconds", type number}, {"reason", type text}}, "en-US")
in
    Typed
