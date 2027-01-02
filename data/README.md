# Data

## UPI-style simulated data
Made by our own simulator. It is not real UPI data. From the project root:

    python -m transactiq.simulator

This writes three files to `data/simulated/`:

| File | Columns |
|---|---|
| `payments.csv` | `payment_id`, `paid_at` (India time), `sender_id`, `receiver_id`, `amount` (rupees), `device_id` |
| `accounts.csv` | `account_id`, `kind` (person or merchant), `category`, `opened_on` |
| `labels.csv` | `payment_id`, `is_fraud`, `scam_type`, `story` |

`labels.csv` holds the answers. Nothing in it is known when a payment is made, so clues must
never use it. `story` says why a payment was created, such as `rent_deposit`.

Options: `--seed`, `--people`, `--merchants`, `--days`, `--out`.

## PaySim source
PaySim: synthetic mobile-money transactions for fraud detection research.

- Kaggle dataset: `ealaxi/paysim1` (https://www.kaggle.com/datasets/ealaxi/paysim1)
- License: CC-BY-SA-4.0
- Citation: E. A. Lopez-Rojas, A. Elmir, and S. Axelsson, "PaySim: A financial
  mobile money simulator for fraud detection", 28th European Modeling and
  Simulation Symposium (EMSS), 2016.

This data is synthetic. It does not contain real UPI or real customer transactions.

## PaySim download
From the project root, with the virtual environment active:

    python -m pip install -r requirements-notebooks.txt
    kaggle datasets download -d ealaxi/paysim1 -p data/raw --unzip

This creates `data/raw/PS_20174392719_1491204439457_log.csv` (about 470 MB).

## BankSim: a test on data we did not make
BankSim: synthetic bank payments, made by other researchers from the patterns in a Spanish
bank's totals.

- Kaggle dataset: `ealaxi/banksim1` (https://www.kaggle.com/datasets/ealaxi/banksim1)
- License: CC BY-NC-SA 4.0. Non-commercial use only, so the data is never committed here.
- Citation: E. A. Lopez-Rojas and S. Axelsson, "BankSim: A bank payment simulation for fraud
  detection research", 26th European Modeling and Simulation Symposium (EMSS), 2014.

With the notebook tools from above installed, this downloads about 82 MB and runs the test:

    kaggle datasets download -d ealaxi/banksim1 -p data/raw --unzip
    python -m transactiq.banksim

## Rules
- `data/raw/` is never edited and never committed (see `.gitignore`).
- Derived data goes in `data/processed/` and simulated data in `data/simulated/`, also never
  committed.
