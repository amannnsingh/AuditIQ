let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_transactions"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"dataset_id", type text}, {"transaction_key", type text}, {"source_row_id", type text}, {"simulation_hour", Int64.Type}, {"transaction_type", type text}, {"amount", Currency.Type}, {"currency", type text}, {"sender_id", type text}, {"receiver_id", type text}, {"sender_opening_balance", Currency.Type}, {"sender_closing_balance", Currency.Type}, {"receiver_opening_balance", Currency.Type}, {"receiver_closing_balance", Currency.Type}}, "en-US")
in
    Typed
