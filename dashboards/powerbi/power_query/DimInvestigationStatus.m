let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_investigation_status"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"investigation_status", type text}, {"status_order", Int64.Type}}, "en-US")
in
    Typed
