let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_audit_exceptions"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"audit_run_id", type text}, {"dataset_id", type text}, {"transaction_key", type text}, {"source_row_id", type text}, {"simulation_hour", Int64.Type}, {"transaction_type", type text}, {"amount", Currency.Type}, {"currency", type text}, {"sender_id", type text}, {"receiver_id", type text}, {"sender_opening_balance", Currency.Type}, {"sender_closing_balance", Currency.Type}, {"receiver_opening_balance", Currency.Type}, {"receiver_closing_balance", Currency.Type}, {"rule_id", type text}, {"control_key", type text}, {"finding_key", type text}, {"classification", type text}, {"observed_value", Currency.Type}, {"expected_value", Currency.Type}, {"threshold", type number}, {"explanation", type text}, {"balance_leg", type text}, {"signed_residual", Currency.Type}, {"structured_evidence", type text}}, "en-US")
in
    Typed
