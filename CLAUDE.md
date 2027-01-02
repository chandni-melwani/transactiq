# TransactIQ

A UPI-style fraud investigation app. It helps a fraud analyst with limited time decide
which payments to check first, and explains why each one looks risky.

This is a portfolio project. The bar is "defensible in interviews": clean design, tests,
reproducibility and honest evaluation.

## Working with the owner

- The owner is new to this project. Claude writes the code.
- On 2027-01-02 the owner approved building everything that is left without stopping for each
  phase. They want it finished quickly, with short plain summaries and Claude doing the
  checking. They still merge each pull request themselves.
- Act as a mentor. Use short, simple explanations, and define a technical term the first
  time it appears.
- Before each phase, explain the idea in plain words. Discuss one topic at a time.
- Be honest, not encouraging. Say directly when an idea is weak or wrong.

## Build rules

1. Work on one part at a time, each on its own branch. Update "Current status" below when a
   part is done.
2. Ask before anything outside the approved plan, such as a new download or a new account.
3. Show the relevant current code before changing it.
4. Keep changes small and within the phase.
5. Write tests for the phase, run them and show the output.
6. Never say something works unless it was run. Say what could not be checked.
7. Say so before running anything slow, installing packages or downloading data.
8. End each phase with:
   - what changed, by file, and why
   - how to run it and see it
   - an "explain it" brief: 3-5 design decisions with their trade-offs
   - known limitations and shortcuts
   - a few interview-style questions for the owner
9. Record decisions in `docs/DECISIONS.md` and limits in `docs/LIMITATIONS.md` (create them
   in Phase 0).
10. Give the owner one pull request to merge for each part.

## Best practice and checking

- Use the standard industry approach by default. Name it, say why it is standard, and say so
  when we choose something simpler.
- The owner is a beginner and may not spot a mistake. Check every step, and raise problems
  without being asked.
- Check current official documentation before using a library feature you are unsure of.
- Before calling a phase done: run all tests and `ruff`, try the feature as a user would,
  review the full diff for bugs, data leakage and secrets, then report what was not checked.
- If something was wrong, say so plainly, fix it and add a test that would have caught it.

## Git and security

- This repository is public. Anything pushed is visible to everyone.
- Never commit directly to `main`. Use one branch per phase, a pull request, then squash
  and merge.
- Commit and push only after the owner says OK. Use Conventional Commits.
- Never commit secrets, `.env` files, API keys, raw data or personal details. Keep settings
  in environment variables, with safe placeholders in `.env.example`.
- Before each commit, check `git status` and the staged diff. Stage files by name, not with
  `git add .`.
- Never ask the owner to paste a password or key into the chat.

## Locked product decisions

- **User:** a fraud analyst who can review about 100 payments a day.
- **Test for any feature:** does it help the analyst decide faster or better?
- **The app advises and the analyst decides.** It never blocks a payment.
- **Data:** our own simulator. Always call it "UPI-style simulated data", never real UPI data.
- **Scams:** account takeover, tricked victim, mule account, testing (tiny then large payment).
- **Clues:** compare each payment with that person's own past: amount against usual, new
  receiver, new device, unusual time, number of recent payments. For receivers: account age,
  sudden jump in senders, how fast money leaves. Many senders alone is not suspicious
  (hospitals and shops have them too).
- **Screens (Streamlit):** 1. Queue, with To check / Check again / Done tabs. 2. Payment
  details, with reasons for and against, both histories, related flagged payments, a note and
  Fraud / Safe / Not sure buttons. 3. Insights, powered by SQL. No login page while local.
- **Not sure:** the payment moves to Check again with its note and stays open until decided.
- **Decision history:** a changed decision adds a new record and never overwrites the old one.
- **Core features:** simulator, risk model, live ranked queue, reasons for each flag,
  fraud/safe decisions, SQL insights page.
- **Avoid circular results:** include innocent payments that look suspicious, hold one scam
  type out of training, and test the method on public data we did not create.
- **Left out:** automatic blocking, chatbots, Kafka, Kubernetes, MLflow, Airflow, Metabase.
- **Optional at the end:** mule network finder, online hosting, and a small Power BI report on
  trends (after Phase 6). Streamlit stays the main app.
- **Order:** get a simple version working end to end first, then improve each part.

## How the parts connect

Simulator -> API -> clues -> model -> PostgreSQL -> API -> dashboard

- The dashboard never touches the database directly. Everything goes through the API. The one
  exception is the optional Power BI report, which would get read-only database access.
- Simulator -> clues -> score -> PostgreSQL is an ETL pipeline (extract, transform, load) in
  plain Python. It checks the data, such as missing values and negative amounts, and is safe to
  run twice without creating duplicates.
- Training and the live app use the same clue code.
- If scoring fails, save the payment as "not scored yet", never as 0. Retry automatically
  and show the number of unscored payments on the dashboard.
- Docker Compose runs PostgreSQL from phase 2 and the whole app by phase 7.

## Build order (approved)

| Phase | Build | Done when |
|---|---|---|
| 0 | Safe repo: ignore rules, secret scanning, ruff, CI, current README, docs files | CI is green |
| 1 | Simulator: normal payments, 4 scams, tricky innocent payments | No single rule catches nearly all fraud |
| 2 | Clues, simple rule score, database, API, ETL data checks | The API returns a day's top 100, and a second run adds no duplicates |
| 3 | Dashboard: queue, payment details, decisions | The app can be demoed end to end |
| 4 | Model against rules, hidden scam test, public data test, PaySim case study | The model's value is shown, or honestly not |
| 5 | Reasons for each flag, live feed | New payments arrive with explanations |
| 6 | Insights page using SQL | Trends and money protected are shown |
| 7 | Final test-set run, one-command start, README, model card, demo video | A fresh clone runs |

Reuse the time split, ranking metrics and tests. Adapt `features.py` for the new clues. Keep
the notebooks as the PaySim case study.

**Faster plan (2027-01-02).** The phases are built as five parts: 1 = phases 2 and 3,
2 = phase 4, 3 = phases 5 and 6, 4 = phase 7, 5 = Power BI report and a small online demo.
The mule network finder comes last, only if the rest works well. The outside dataset needs the
owner's OK before it is downloaded.

## Evaluation rules

- Split by time, never randomly. Features may use only information known before the payment.
- Report PR-AUC, Precision@K and Recall@K beside simple rules and the best possible score.
- Show results per day as well as averages. Use the test set once, at the end.
- PaySim is a case study only. The rule `amount == oldbalanceOrg` catches about 98% of its
  fraud in the train and validation days with no false alarms, and `hour` is largely a
  simulator effect.
- Simulated data: days 1-60 train, 61-75 validation, 76-90 test. Do not score the test days
  before Phase 7. Never use account, device or payment IDs as model inputs.
- The single-rule pass lines in `rule_check.py` were agreed before building. Do not move them.

## Environment

- Windows, PowerShell, Python 3.12, 16 GB RAM, RTX 3050 (4 GB). Everything must run on this
  laptop. Keep training scripts runnable on Kaggle too.
- Stack: pandas, scikit-learn, XGBoost, SHAP, PostgreSQL, SQLAlchemy, FastAPI, Streamlit,
  Docker Compose, pytest, ruff, pre-commit, GitHub Actions. Many are not installed yet.
- Activate: `.venv\Scripts\Activate.ps1`
- Install: `python -m pip install --require-hashes --only-binary :all: -r requirements-dev.lock`,
  then `python -m pip install --no-deps -e .`, then `pre-commit install`
- Everything in Docker: `docker compose up --build`
- After changing `requirements.txt` or `requirements-dev.txt`, rebuild both lock files with the
  commands at the top of those two files. CI and local installs use the lock file.
- Notebooks and data download: `python -m pip install -r requirements-notebooks.txt`
- Make data: `python -m transactiq.simulator` (saved in `data/simulated/`, never committed)
- Try single rules on it: `python -m transactiq.rule_check`
- Train the model: `python -m transactiq.train` (saved in `models/`, never committed), then
  `python -m transactiq.load_data --rescore`
- Start the database: copy `.env.example` to `.env`, set a password, then
  `docker compose up -d --wait db`. Load data: `python -m transactiq.load_data`
- API: `uvicorn transactiq.api:app`. Dashboard:
  `streamlit run src/transactiq/dashboard/app.py`
- Test on outside data: `python -m transactiq.banksim`. Power BI data:
  `python -m transactiq.reporting`. Does following the money help: `python -m transactiq.follow_up`
- Live feed: `python -m transactiq.feed`. Pretend decisions: `python -m transactiq.demo`
- Test: `python -m pytest` (database tests are skipped if PostgreSQL is not running)
- Lint and format: `ruff check .` and `ruff format .`

## Current status

- Built: PaySim features, time split, ranking metrics and three notebooks.
- Phase 0 (safe repo) is done.
- Phase 1 (simulator and single-rule check) is done.
- Part 1 (clues, rule score, database, API, dashboard) is built on `feat/part-1-working-app`.
- Part 2 (the model) is built on `feat/part-2-model`, on top of Part 1. The test on outside
  public data waits for the owner's OK to download it.
- Part 3 (live feed and insights page) is built on `feat/part-3-live-insights`, on top of
  Part 2.
- Part 4 (final test, one-command start, model card, guide) is built on `feat/part-4-final`, on
  top of Part 3. The final test has been run. Do not run it again after changing the model.
- Part 5 is on `feat/part-5-outside-data`, on top of Part 4. Built: the BankSim test, Power BI
  views and guide, the online demo and Follow the money.
- Waiting for the owner: merging, the OK to download BankSim, installing Power BI Desktop and a
  Streamlit Community Cloud account.
