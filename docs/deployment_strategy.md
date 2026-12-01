# Free deployment feasibility

Phase 8A recommends an isolated, read-only recruiter demo on Streamlit Community Cloud. Use a separate entry point that reads a small approved precomputed aggregate bundle. Keep charts, frozen evaluation and methodology. Use clearly labeled fabricated case examples if needed. Omit upload, audit execution, exports of row-level data, investigation writes and all database connection code from the public entry point. Keep the full application and PostgreSQL workspace local.

| Option | Free-tier constraints and implications |
| --- | --- |
| Streamlit Community Cloud | GitHub-backed deployment. Documentation lists indicative CPU of 0.078–2 cores and memory of 690 MB–2.7 GB, figures that can change. After 12 hours without traffic, an app sleeps and a visitor can wake it. Keep startup work and dependencies small. [Resource and sleep policy](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app#app-resources-and-limits) |
| Community Cloud + Neon | Current free pricing lists 1 GB storage and 100 compute-unit hours monthly per project with compute scaling. Suspend/resume can add cold-start latency. Measure indexes, audit history, concurrent sessions and transfer before considering a hosted subset. [Free pricing](https://neon.com/pricing) |
| Community Cloud + Supabase | 500 MB database per project and shared compute. Free projects can pause after a week of low activity. Adding a database is an additional availability and authentication dependency. [Free limits and pausing](https://supabase.com/kb/faqs/platform/database-only-cost) |
| Community Cloud + approved aggregates | No network database, database secret, shared writable state, or upload path. Small immutable aggregates support executive charts and holdout evaluation within a modest memory budget. Streamlit hibernation still applies. |

For a future hosted subset, import approved reporting aggregates only, store credentials in the host secret store, use certificate-verified TLS with bounded connection pooling, and grant the app a dedicated SELECT-only role. Exclude label tables, transaction-level exports, case notes and write access. The existing local read-only UI switch is useful for local viewing and provides no database access control. [Streamlit secrets guidance](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)

The local PostgreSQL database measured 540,252,703 bytes (about 515 MiB) before any hosted migration or growth allowance. This exceeds the documented Supabase free database allowance. Neon has more advertised storage, but importing the full operational database would expose unnecessary records and couple the demo to a second service.

Phase 8C deployed the approved aggregate-only [public demo](https://auditiq-amannnsingh.streamlit.app/) on Community Cloud with Python 3.12 and no secrets. [Deployment and aggregate reproduction](../public_demo/README.md)
