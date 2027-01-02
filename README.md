# TransactIQ

A UPI-style fraud investigation app. A fraud analyst can check only about 100 payments a
day. TransactIQ aims to show which ones to check first, and why each one looks risky.

It advises and the analyst decides. It never blocks a payment.

> **Data note:** this project uses no real UPI or customer data. The app runs on
> UPI-style simulated data from its own simulator. The early experiments use PaySim, a public
> synthetic dataset. Results show the method, not real-world fraud detection performance.

## Result

On 15 days it had never seen, with 100 payments checked a day, the model caught **72% of fraud,
against 38% for simple rules**. About 8% of its checks were fraud, and the best possible is 11%.
This is on simulated data. Details and weak points are in the [model card](docs/MODEL_CARD.md).

![Six screens of the app, one after another](docs/images/demo.gif)

New here? Read [TransactIQ in plain English](docs/GUIDE.md) first.

## Start it with one command

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) and nothing else. Copy
`.env.example` to `.env`, change the password in it, then run:

```powershell
docker compose up --build
```

The first start takes several minutes: it makes the data, trains the model and fills the
database. Then open http://localhost:8501. Stop it with Ctrl+C. Later starts are much quicker.

To see it with something in it, run these in a second terminal. The first adds pretend past
decisions for the Insights page, and the second sends live payments:

```powershell
docker compose exec api python -m transactiq.demo
```

```powershell
docker compose exec api python -m transactiq.feed
```

## What it looks like

The day's riskiest payments, with the main reasons:

![List of payments to review, ordered by risk](docs/images/queue.jpg)

One payment, with reasons for and against:

![Details of one payment](docs/images/payment.jpg)

Where the money went after a confirmed fraud, and which payments to check next:

![Accounts linked by fraud payments](docs/images/follow.jpg)

What the decisions add up to. These decisions are pretend ones, made by the demo command:

![Insights page with charts](docs/images/insights.jpg)

## Status

| Part | State |
|---|---|
| Simulator with four scam types and tricky innocent payments | Built |
| Clues, rules and a trained model, with reasons for each flag | Built |
| PostgreSQL, API, live feed and the analyst's screens | Built |
| Insights page in SQL | Built |
| One-command start and final test | Built |
| Follow the money: finds payments linked to confirmed fraud | Built |
| PaySim case study | Built |
| The same method on public data made by someone else | Written, waiting for the download |
| [Power BI report](docs/POWER_BI.md) | Data ready, report not built |
| [Online demo](docs/ONLINE_DEMO.md) | Ready, not online yet |

## Design

Simulator -> API -> clues -> model -> PostgreSQL -> API -> dashboard

A clue is a comparison with that person's own past, such as an unusual amount or a new
receiver.

## Set up for working on the code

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

Trained on days 15-60 and measured on days 61-75, with 100 payments checked a day. These are the
practice results. The final ones are in the [model card](docs/MODEL_CARD.md).

| Order of checking | Fraud caught | Checks that were fraud | PR-AUC |
|---|---|---|---|
| Random (average) | 2.4% | 0.3% | 0.003 |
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

## Follow the money

Stolen money usually goes to a mule account, which is someone else's account used to move it
on. When the analyst marks a payment as fraud, the app lists payments linked to it: money the
receiver sent on within a day, and other payments into the same account within three days.

```powershell
python -m transactiq.follow_up
```

This measures whether that helps, on days 61-75 of three simulated worlds:

| World | Fraud | In the daily top 100 | Extra checks a day | More fraud found | By checking further down the list |
|---|---|---|---|---|---|
| Seed 7 | 200 | 151 | 15 | **27** | 2 |
| Seed 8 | 195 | 139 | 18 | **36** | 10 |
| Seed 9 | 174 | 140 | 15 | **17** | 4 |

It assumes the analyst recognises every fraud in the top 100. This is practice data, not the
final test.

## Run the app without the app containers

Useful while changing code. Needs Docker Desktop for the database, the data from above, and
`.env` as described at the top.

```powershell
docker compose up -d --wait db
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

- [Plain-English guide](docs/GUIDE.md): the whole project on one page
- [Model card](docs/MODEL_CARD.md): what the model is, its results and weak points
- [Decisions](docs/DECISIONS.md): what was chosen and why
- [Limitations](docs/LIMITATIONS.md): what is weak, missing or simplified
