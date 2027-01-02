# Data

## Source
PaySim: synthetic mobile-money transactions for fraud detection research.

- Kaggle dataset: `ealaxi/paysim1` (https://www.kaggle.com/datasets/ealaxi/paysim1)
- License: CC-BY-SA-4.0
- Citation: E. A. Lopez-Rojas, A. Elmir, and S. Axelsson, "PaySim: A financial
  mobile money simulator for fraud detection", 28th European Modeling and
  Simulation Symposium (EMSS), 2016.

This data is synthetic. It does not contain real UPI or real customer transactions.

## Download
From the project root, with the virtual environment active:

    python -m pip install -r requirements-notebooks.txt
    kaggle datasets download -d ealaxi/paysim1 -p data/raw --unzip

This creates `data/raw/PS_20174392719_1491204439457_log.csv` (about 470 MB).

## Rules
- `data/raw/` is never edited and never committed (see `.gitignore`).
- Derived data goes in `data/processed/`, also never committed.
