let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_investigation_events"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"event_id", Int64.Type}, {"case_id", type text}, {"event_type", type text}, {"reviewer", type text}, {"note", type text}, {"event_utc", type datetime}}, "en-US")
in
    Typed
