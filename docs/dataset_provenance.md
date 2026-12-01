# PaySim provenance

| Field | Value |
| --- | --- |
| Publisher | Edgar Lopez-Rojas (Kaggle account `ealaxi`) |
| Dataset | Synthetic Financial Datasets For Fraud Detection (PaySim) |
| Source | [Kaggle listing](https://www.kaggle.com/datasets/ealaxi/paysim1) |
| Original archive member | `PS_20174392719_1491204439457_log.csv` |
| Acquired | 2026-12-01 |
| Method | [Kaggle dataset download endpoint](https://www.kaggle.com/api/v1/datasets/download/ealaxi/paysim1), saved as `data/raw/paysim1.zip` |
| License | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), as listed in [Kaggle metadata](https://www.kaggle.com/ealaxi/paysim1/metadata) |
| Integrity | CSV byte count and SHA-256 recorded in [the profile](../data/reports/initial_data_profile.json) |

The publisher generated this release with the PaySim mobile-money simulator, using characteristics derived from private mobile-money logs. The published transaction rows are simulated. [PaySim simulator and research references](https://github.com/EdgarLopezPhD/PaySim)

If sharing the dataset, credit the publisher, link the source and license, and indicate changes. Apply CC BY-SA 4.0 or a permitted compatible license to shared adaptations. This repository keeps both the raw and working transaction records local. [License terms](https://creativecommons.org/licenses/by-sa/4.0/legalcode)

## Reacquire the CSV

From the project root in PowerShell, use the official endpoint:

```powershell
curl.exe --fail --location --output data/raw/paysim1.zip https://www.kaggle.com/api/v1/datasets/download/ealaxi/paysim1
python -m zipfile -e data/raw/paysim1.zip data/raw
```

If the endpoint requires sign-in, open the Kaggle listing, sign in to your account, click **Download**, and extract `PS_20174392719_1491204439457_log.csv` into `AuditIQ/data/raw/`. Kaggle also provides an authenticated CLI for downloads. [Kaggle CLI dataset commands](https://github.com/Kaggle/kaggle-cli/blob/main/docs/datasets.md)

Supply the actual acquisition date to `main.py --acquired-on YYYY-MM-DD`. Compare the resulting CSV hash to the checked-in profile when reproducing this run.
