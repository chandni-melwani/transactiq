# Decisions

What was chosen, why, and what it costs. Newest phase last. If a decision changes, add a new
entry instead of rewriting the old one.

## Planning

| Decision | Why | Trade-off |
|---|---|---|
| The user is a fraud analyst who can review about 100 payments a day | Gives every feature one test: does it help them decide faster or better? | Other users are not served |
| The app advises and never blocks a payment | A wrong block hurts an innocent person | Fraud continues until someone reviews it |
| Use our own simulator, called "UPI-style simulated data" | We know of no public labelled UPI data, and PaySim is too easy to predict | We could end up testing our own assumptions |
| Include innocent payments that look suspicious, hold one scam type out of training, and test on public data we did not create | Reduces that circular testing | More work, and scores will look lower |
| Compare each payment with that person's own past | A normal amount for one person is odd for another | New users have little history |
| Many senders alone is not suspicious | Hospitals and shops have many senders too | Mule accounts need several clues together |
| "Not sure" keeps a payment open in Check again | Doubt should not be recorded as an answer | That list can grow |
| A changed decision adds a record and never overwrites | Keeps an audit trail | Slightly more complex queries |
| The dashboard uses only the API, never the database | One place for rules and checks | One more layer to build |
| Training and the live app share the same clue code | Stops the two from drifting apart | The code must suit both batch and live use |
| If scoring fails, save "not scored yet", never 0 | A 0 would look safe | Needs retries and a visible count |
| Split data by time, never randomly | Real models predict the future from the past | Less even splits |
| Judge with PR-AUC, Precision@K and Recall@K, beside simple rules | Fraud is rare, so accuracy misleads, and K matches the analyst's day | Harder to explain than accuracy |
| Leave out automatic blocking, chatbots, Kafka, Kubernetes and MLflow | They do not help this analyst at this size | Less to show for large-scale systems |
| Build a simple end-to-end version first, then improve each part | Problems between parts show up early | Early versions look basic |

## Phase 0: safe repo

| Decision | Why | Trade-off |
|---|---|---|
| Ruff for both linting and formatting | One fast, widely used tool instead of several | Skips notebooks, so their code is not checked |
| Pre-commit hooks with gitleaks | Stops a secret before it enters git history | Each clone must run `pre-commit install`, and `--no-verify` skips it |
| CI repeats ruff and pytest | Nobody can forget to run them | Does not repeat the secret scan |
| CI has read-only permission, and actions are pinned to commit IDs | Limits the harm from a compromised action | IDs must be updated by hand |
| Three requirements files: run, dev and notebooks | CI and the future app skip Jupyter | More files, and the ruff version is written in two places |
| Pin direct dependencies only | Simple, and enough at this size | Indirect packages can still change. A lock file is the stricter standard |
| Lock every CI package with hashes, and run no setup scripts (replaces the row above for CI) | SonarCloud flagged the first version. This stops silent changes and tampered downloads | The lock file must be rebuilt with `uv` when a package changes |
| Keep SonarCloud, which was already connected | Found an unsafe install step that ruff and gitleaks do not look for | Its warnings need judgement, and it is set up outside this repo |
