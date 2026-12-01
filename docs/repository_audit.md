# Repository audit

| Location | Classification | Publication disposition |
| --- | --- | --- |
| `src/`, `main.py`, `etl.py`, `paysim_window.py` | ETL, reporting, audit, risk and evaluation source | Candidate |
| `app.py`, `src/ui/` and workspace modules, `.streamlit/config.toml` | Streamlit entry point, components and safe loopback settings | Candidate |
| `database/` | Versioned migrations and analytical SQL | Candidate |
| `dashboards/powerbi/` | Editable report, semantic model, Power Query, DAX, schemas and verification summaries | Candidate |
| `tests/`, `notebooks/`, `docs/` | Tests, notebook source, documentation and two reviewed screenshots | Candidate |
| Root requirements, `config.yaml`, `.env.example` | Pinned dependency groups and reproducible settings | Candidate |
| `.env`, virtualenv, caches and IDE state | Working credentials, generated environments and local tooling | Local |
| `data/raw/`, `data/processed/`, most of `data/reports/` | Original dataset, working datasets, labels, audit/risk outputs, Power BI QA, imported reports and evidence | Local |
| `data/reports/initial_data_profile.json` | Dataset-level aggregate and checksum | Candidate |

Opening inventory measured 2,042,230,310 logical bytes across 34,031 files, excluding Git metadata created during the inventory. Data accounted for roughly 1.06 GB and the environment 0.98 GB. The largest files were the raw CSV (493.5 MB), its archive (186.4 MB), calibration transactions (73.7 MB), QA risk scores (60.2 MB), QA audit exceptions (47.6 MB), and imported PBIX exports (35.3 MB each). These remain local.

The raw archive and extracted CSV are intentionally redundant for acquisition and reproduction. The older PBIX is a recovery baseline. Desktop QA and its snapshot support offline reproduction. `pages/.gitkeep` is a vestige of the layout before app-managed navigation. Python bytecode and notebook checkpoints are regenerable. All existing files were retained.

## Dependency review

Verified Windows baseline is Python 3.12.2 and the local PostgreSQL server reports 19.0. Compatibility outside that environment has not been established. The base requirements serve the CLI and database, the app group serves Streamlit and Plotly, and the EDA group adds the analytics and notebook tools. Both optional groups pin pandas to 2.3.3. The matching duplicate is intentional for independent installation. Use all three groups for full regression coverage. JupyterLab, ipykernel and nbconvert are useful for notebooks and are unnecessary for a minimal Streamlit-only install. Desktop JSON schema validation uses the optional `jsonschema` package separately (verified installed version 4.26.0). The deployed demo should have its own minimal requirements. The working dependency pins were preserved.

The local regression passed all 57 tests in 23.248 seconds. The read-only database check confirmed 1,058,803 transactions and the frozen fingerprint. The database occupies 540,252,703 bytes, above Supabase's documented free quota even before planning headroom. A different provider's advertised capacity does not establish compatibility or suitability.

Git's full candidate list was reviewed through file-type and path checks and a filename-only text scan. It contained 257 files, with the largest candidate under 122 KB. The reviewed list is stored locally as `data/reports/phase8a-publication-candidates.txt`. No candidates were staged or committed.
