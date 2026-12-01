let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_dataset"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"dataset_id", type text}, {"dataset", type text}, {"source_filename", type text}, {"detail_available", type logical}, {"loaded_rows", Int64.Type}}, "en-US")
in
    Typed
