# PaySim data licensing and attribution

Audit IQ uses Edgar Lopez-Rojas's **Synthetic Financial Datasets For Fraud Detection** release (`ealaxi/paysim1`). PaySim simulates mobile-money transfers using characteristics derived from private logs. The downloadable records and outcome flags are simulated. The original private logs are outside this project. Cite E. A. Lopez-Rojas, A. Elmir and S. Axelsson, *PaySim: A financial mobile money simulator for fraud detection*, EMSS 2016. [Kaggle release](https://www.kaggle.com/datasets/ealaxi/paysim1) · [Original paper](https://www.msc-les.org/proceedings/emss/emss2016/emss2016_249.html)

The acquisition record identifies CC BY-SA 4.0 for this Kaggle release. Kaggle's live metadata page did not expose the license field to the browsing tool during Phase 8A. Confirm the license field for the exact release before sharing any data. Under CC BY-SA 4.0, sharing entails credit, source and license links, and indicating changes. Distributed adaptations must use the same or a permitted compatible license, with no additional legal or technological restrictions. [Recorded provenance](dataset_provenance.md) · [Kaggle metadata](https://www.kaggle.com/datasets/ealaxi/paysim1/metadata) · [License text](https://creativecommons.org/licenses/by-sa/4.0/legalcode)

- Keep the raw archive, row-level subsets, transaction-level labels, prediction files, snapshots and imported PBIX files local. Labels and predictions are reproducible evaluation inputs and evidence.
- For a future release of samples or derived data, review the exact output and record its provenance and transformations. Treat extractable rows and substantial extracts as data redistribution. Use reviewed aggregate screenshots in the repository and independently fabricated examples or reviewed attributed aggregates for a future demo.
- The [MIT License](../LICENSE) covers original Audit IQ code and materials that Aman Singh has the right to license. PaySim and other third-party materials retain their own terms.

Follow [acquisition and preprocessing instructions](dataset_provenance.md). Compare the CSV checksum with the [aggregate profile](../data/reports/initial_data_profile.json) before reproducing the frozen windows.

Phase 8C verified the CC BY-SA 4.0 designation on the publisher's official Kaggle metadata. The limited public demo bundle contains cohort-level aggregates with attribution, transformation notes and CC BY-SA 4.0 terms. [Public demo data notes](../public_demo/README.md)
