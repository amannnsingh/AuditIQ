let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_transaction_identity"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"transaction_key", type text}}, "en-US")
in
    Typed
