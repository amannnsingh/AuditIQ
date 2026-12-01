let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_investigations"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"case_id", type text}, {"scope_key", type text}, {"transaction_key", type text}, {"investigation_status", type text}, {"priority", type text}, {"reviewer", type text}, {"created_utc", type datetime}, {"updated_utc", type datetime}, {"resolution", type text}, {"resolution_hours", type number}}, "en-US")
in
    Typed
