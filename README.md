# TransactIQ

A UPI-style fraud investigation app. A fraud analyst can check only about 100 payments a
day. TransactIQ aims to show which ones to check first, and why each one looks risky.

It advises and the analyst decides. It never blocks a payment.

> **Data note:** this project uses no real UPI or customer data. The app will run on
> UPI-style simulated data from its own simulator. The early experiments use PaySim, a public
> synthetic dataset. Results show the method, not real-world fraud detection performance.

## Status

Work in progress. The app runs from end to end: live payments arrive, a trained model ranks
them, and an analyst decides.

| Part | State |
|---|---|
| PaySim case study: features, time split, ranking metrics, baseline model | Built |
| Repo safety: secret scanning, linting, tests in CI | Built |
| Simulator with four scam types and tricky innocent payments | Built |
| Clues, simple rule score, PostgreSQL, API | Built |
| Dashboard: queue, payment details, decisions | Built |
| Model compared with simple rules | Built |
| Same method on public data we did not make | Waiting for a download |
| Reasons for each flag | Built |
| Live feed | Built |
| SQL insights page | Built |
| One-command start, final test, model card, demo video | Next |

## Design

Simulator -> API -> clues -> model -> PostgreSQL -> API -> dashboard

A clue is a comparison with that person's own past, such as an unusual amount or a new
receiver.

## Set up

Needs Python 3.12. On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --require-hashes --only-binary :all: -r requirements-dev.lock
python -m pip install --no-deps -e .
pre-commit install
```

The first commit can take a few minutes, because pre-commit downloads its tools once.

## Make the data

```powershell
python -m transactiq.simulator
```

This saves about 350,000 payments by 2,000 people over 90 days in `data/simulated/`. About 0.3%
are fraud. The same seed gives the same data. Columns are described in
[data/README.md](data/README.md).

**Can one simple rule solve it?** If so, a model would prove nothing. This command tries every
single clue as a rule, on three seeds:

```powershell
python -m transactiq.rule_check
```

| Check, with 100 payments reviewed a day | Best single rule | Pass line |
|---|---|---|
| Fraud caught, all scams | 20-23% | at most 50% |
| Fraud caught, any one scam type | 59% | at most 80% |
| Fraud caught by a rule that is right at least half the time | 4% | at most 20% |

The pass lines were set before the simulator was built.

## Train the model

```powershell
python -m transactiq.train
```

This takes about two minutes and saves the model in `models/`. The app uses it if it is there,
and the simple rules if not.

Trained on days 15-60 and measured on days 61-75, with 100 payments checked a day:

| Order of checking | Fraud caught | Checks that were fraud | PR-AUC |
|---|---|---|---|
| Random | 0.5% | 0.1% | 0.003 |
| Largest amount against usual | 19% | 2.5% | 0.017 |
| Simple rules | 38% | 5.0% | 0.057 |
| Logistic regression | 57% | 7.6% | 0.207 |
| **XGBoost model** | **76%** | **10.1%** | **0.468** |
| Best possible | 100% | 13.3% | 1.000 |

PR-AUC sums up how well fraud is ranked above everything else, from 0 to 1. The model catches
38 percentage points more fraud than the rules (95% range 31 to 45). Most checks are still
innocent payments: only about 13 payments a day are fraud, so 13.3% is the most anyone could
reach.

**What about a scam it has never seen?** Each row hides one scam type during training:

| Scam | Simple rules | Model, scam hidden | Model, scam seen |
|---|---|---|---|
| Account takeover | 51% | 73% | 91% |
| Tricked victim | 31% | 45% | 55% |
| Mule account | 33% | 38% | 73% |
| Testing | 39% | 56% | 86% |

The model still beats the rules, but it loses a lot, and for mule accounts the gain nearly
disappears. New kinds of scam need new examples.

On two other sets of simulated people, without retraining, it caught 71% and 81% of fraud,
against 29% and 43% for the rules.

## Run the app

Needs Docker Desktop, and the data from the step above. Copy `.env.example` to `.env` and change
the password first.

```powershell
docker compose up -d --wait
python -m transactiq.load_data
```

Then start these in two separate terminals, and open http://localhost:8501:

```powershell
uvicorn transactiq.api:app
```

```powershell
streamlit run src/transactiq/dashboard/app.py
```

Loading takes about a minute and keeps back the last 15 days. Running it again adds nothing.

**Watch payments arrive.** With the app running, this sends the kept-back payments one at a
time. Each is saved and scored in about 0.3 seconds. Stop it with Ctrl+C.

```powershell
python -m transactiq.feed
```

**Fill the Insights page.** It counts the analyst's decisions, so it starts empty. This adds
pretend decisions for past days, and `--remove` takes them out again:

```powershell
python -m transactiq.demo
```

The SQL behind the page is in [insights.py](src/transactiq/insights.py).

## Run the checks

```powershell
python -m pytest
ruff check .
ruff format --check .
```

To run the notebooks, see [data/README.md](data/README.md). The tests do not need PaySim. The
database tests are skipped if PostgreSQL is not running.

## More

- [Decisions](docs/DECISIONS.md): what was chosen and why
- [Limitations](docs/LIMITATIONS.md): what is weak, missing or simplified
