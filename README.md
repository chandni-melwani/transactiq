# TransactIQ

A UPI-style fraud investigation app. A fraud analyst can check only about 100 payments a
day. TransactIQ aims to show which ones to check first, and why each one looks risky.

It advises and the analyst decides. It never blocks a payment.

> **Data note:** this project uses no real UPI or customer data. The app will run on
> UPI-style simulated data from its own simulator. The early experiments use PaySim, a public
> synthetic dataset. Results show the method, not real-world fraud detection performance.

## Status

Work in progress. The app runs from end to end with a simple rule score. There is no model yet.

| Part | State |
|---|---|
| PaySim case study: features, time split, ranking metrics, baseline model | Built |
| Repo safety: secret scanning, linting, tests in CI | Built |
| Simulator with four scam types and tricky innocent payments | Built |
| Clues, simple rule score, PostgreSQL, API | Built |
| Dashboard: queue, payment details, decisions | Built |
| Model compared with simple rules | Next |
| Reasons for each flag, live feed | Planned |
| SQL insights page | Planned |
| One-command start, model card, demo video | Planned |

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
