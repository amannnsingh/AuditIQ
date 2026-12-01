let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_risk_category"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"category", type text}, {"risk_category", type text}, {"category_order", Int64.Type}}, "en-US")
in
    Typed
