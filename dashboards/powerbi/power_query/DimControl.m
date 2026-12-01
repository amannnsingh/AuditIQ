let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_control"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"control_key", type text}, {"rule_id", type text}, {"rule_name", type text}, {"version", Int64.Type}}, "en-US")
in
    Typed
