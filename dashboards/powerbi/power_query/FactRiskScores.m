let
    Source = PostgreSQL.Database(PgServer, PgDatabase, [CreateNavigationProperties=false]),
    Approved = Source{[Schema="public", Item="bi_risk_scores"]}[Data],
    Typed = Table.TransformColumnTypes(Approved, {{"scope_key", type text}, {"audit_run_id", type text}, {"dataset_id", type text}, {"transaction_key", type text}, {"source_row_id", type text}, {"simulation_hour", Int64.Type}, {"transaction_type", type text}, {"amount", Currency.Type}, {"currency", type text}, {"sender_id", type text}, {"receiver_id", type text}, {"sender_opening_balance", Currency.Type}, {"sender_closing_balance", Currency.Type}, {"receiver_opening_balance", Currency.Type}, {"receiver_closing_balance", Currency.Type}, {"final_score", Int64.Type}, {"raw_score", Int64.Type}, {"category", type text}, {"review_trigger", type logical}, {"diagnostic_only", type logical}, {"triggered_count", Int64.Type}, {"triggered_controls", type text}, {"investigation_status", type text}, {"contributions", type text}, {"amount_cap_adjustment", Int64.Type}, {"overall_cap_adjustment", Int64.Type}, {"risk_explanation", type text}, {"evaluated_control_count", Int64.Type}}, "en-US")
in
    Typed
