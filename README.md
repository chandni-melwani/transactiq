# TransactIQ

A UPI-style fraud investigation app. A fraud analyst can check only about 100 payments a
day. TransactIQ aims to show which ones to check first, and why each one looks risky.

It advises and the analyst decides. It never blocks a payment.

> **Data note:** this project uses no real UPI or customer data. The app will run on
> UPI-style simulated data from its own simulator. The early experiments use PaySim, a public
> synthetic dataset. Results show the method, not real-world fraud detection performance.

## Status

Early work in progress. There is no app to run yet.

| Part | State |
|---|---|
| PaySim case study: features, time split, ranking metrics, baseline model | Built |
| Repo safety: secret scanning, linting, tests in CI | Built |
| Simulator with four scam types and tricky innocent payments | Next |
| Clues, simple rule score, PostgreSQL, API | Planned |
| Dashboard: queue, payment details, decisions | Planned |
| Model compared with simple rules | Planned |
| Reasons for each flag, live feed | Planned |
| SQL insights page | Planned |
| One-command start, model card, demo video | Planned |

## Planned design

Simulator -> API -> clues -> model -> PostgreSQL -> API -> dashboard

A clue is a comparison with that person's own past, such as an unusual amount or a new
receiver.

## Set up

Needs Python 3.12. On Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
pre-commit install
```

The first commit can take a few minutes, because pre-commit downloads its tools once.

## Run the checks

```powershell
python -m pytest
ruff check .
ruff format --check .
```

To run the notebooks, see [data/README.md](data/README.md). The tests do not need the dataset.

## More

- [Decisions](docs/DECISIONS.md): what was chosen and why
- [Limitations](docs/LIMITATIONS.md): what is weak, missing or simplified
