-- Execute in audit_iq as its administrator after migration 010.
GRANT CONNECT ON DATABASE audit_iq TO audit_iq_reporting;
GRANT USAGE ON SCHEMA public TO audit_iq_reporting;
GRANT SELECT ON public.bi_dataset, public.bi_transactions, public.bi_type, public.bi_hour,
 public.bi_transaction_identity, public.bi_scope, public.bi_control, public.bi_risk_category,
 public.bi_investigation_status, public.bi_audit_exceptions, public.bi_risk_scores,
 public.bi_control_execution, public.bi_investigations, public.bi_investigation_events, public.bi_evaluation
TO audit_iq_reporting;
