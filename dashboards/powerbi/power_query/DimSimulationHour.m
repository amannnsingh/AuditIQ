let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_hour"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"simulation_hour", Int64.Type}}, "en-US")
in
    Typed
