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

## Plan additions, approved 2027-01-02

| Decision | Why | Trade-off |
|---|---|---|
| Phase 2 is a proper ETL pipeline in Python, with data checks and safe re-runs | Bad or repeated data should never reach the analyst | More code than a one-off script |
| Optional Power BI report after Phase 6, with read-only database access | Useful for trends, and common in analyst jobs | The one exception to "only through the API" |
| Leave out Airflow | One small pipeline, heavy setup, and no native Windows support | Less to show for data engineering jobs |
| Leave out Metabase | Power BI covers the same need | Power BI Desktop runs on Windows only |

## Phase 1: simulator

| Decision | Why | Trade-off |
|---|---|---|
| Write a recipe for each kind of person and scam, with random variation | Easy to explain and test, and we have no real data to copy | Only contains behaviour we thought of |
| Keep the answers in a separate `labels.csv` | Clue code cannot use them by accident | One join when training |
| No balance columns | They were PaySim's giveaway | "Emptied the account" cannot be a clue |
| Random IDs, and random order within the same second | Otherwise scam accounts or payments could stand out | IDs are harder to read |
| Mules are ordinary people with ordinary payments | Real mule accounts are often borrowed, and a special account type would be a giveaway | Harder to detect |
| Label a mule's outgoing payments as `mule_account`. The incoming payment keeps the label of the scam that caused it | Each payment gets one clear label | A mule's own spending is labelled innocent |
| More innocent lookalikes than scams | Otherwise "looks odd" would mean "is fraud" | Scores will look lower |
| A 5,000 rupee limit for 24 hours after a new phone, for everyone | [Cashfree's UPI limits page](https://www.cashfree.com/docs/payments/manage/payment-methods/upi-transaction-limits) describes it. A large bill on a brand-new phone is not possible | Banks may apply stricter limits |
| Set typical amounts near published averages, such as [1,238 rupees in October 2026](https://fintechbiznews.com/fintech-technology/avg-upi-ticket-size-shrunk-to-rs1238-in-oct26-yy) | Gives the data one outside check | Averages can match while details do not |
| Fix the single-rule pass lines before building: 50% of all fraud, 80% of one scam, 20% for a rule that is right half the time | Stops us moving the line to suit the result | The exact numbers are a judgement |
| Check days 15-75 on three seeds | Shows the result is not luck, and keeps the last 15 days for the final test | Less data in the check |
| Pin NumPy and install from the lock file locally too | The laptop had a different NumPy from CI, which can change the data for the same seed | Longer install commands |
| Save CSV, not Parquet | Opens anywhere and needs no new package | Bigger and slower files |
| Accept SonarCloud's lock-file warning (`text:S8565`) | CI already installs hash-checked versions, and the rule does not recognise our file name. pip still marks the recognised `pylock.toml` as experimental | The owner must accept it on their site |

Changes made after the first passing run, both for realism and not to change the result:

- Typical merchant amounts were lowered, because their average (815 rupees) was above
  published figures (roughly 590 to 640).
- Fake-shop scams now go to a few dishonest shops. They were going to popular genuine shops,
  which made those labels wrong.

## Part 1: working app

| Decision | Why | Trade-off |
|---|---|---|
| Build the rest in five larger parts, without stopping for approval each time | The owner wants to finish quickly | Bigger pull requests, and fewer chances to change course |
| One `build_clues` function for bulk and live scoring, tested to give the same answers | A difference between training and live use is a common cause of silent failure | The live app rebuilds history for each payment |
| A points score first | The standard baseline. A model must beat it to be worth having | The points are judgement |
| "Not scored yet" is a missing row, not a 0 | A 0 would look safe | Queries must handle the gap |
| The day's top 100 is fixed before decided payments are removed | The list shrinks as work is done, so 100 a day stays 100 | Payment 101 is never shown |
| Show reasons against as well as for | The analyst should weigh a case, not only confirm it | More to read |
| Save the score an analyst saw with each decision | The score can change later | A little repeated data |
| Load with `COPY` and `ON CONFLICT DO NOTHING` | Fast, and safe to run twice | PostgreSQL only |
| Keep reasons only for each day's top 200 | Writing them for every payment was slow and would rarely be read | Others are worked out when opened |
| Create tables in code, without Alembic migrations | One developer and data that can be rebuilt. Alembic is the standard for a live system | Changing a table means rebuilding it |
| Keep days 76-90 out of the app for now | They are for the live feed and the final test | The app looks 15 days shorter |

## Part 2: model

| Decision | Why | Trade-off |
|---|---|---|
| XGBoost | The usual first choice for tables of numbers. It handles clues that only matter together | Harder to read than rules |
| Compare with random order, one clue, the rules and logistic regression | A model is only worth having if it beats simpler choices | More to report |
| Choose settings on days 46-60, inside training | The validation days then play no part in the choice | Settings come from less data |
| Try only four settings | More tries on few scams mostly fits luck | A better setting may exist |
| No extra weight for fraud | Only the order matters here, and weights distort the output | The raw output is not meant to be read |
| Give the gain as a range, by resampling whole days | Payments on one day are related, so single payments would look too certain | 15 days is a small sample |
| Hide each scam type in turn | Shows what happens with a scam nobody has seen | Four extra trainings |
| Turn the output into 0-100 using training payments | Easy to read, and keeps the model's order | It is a ranking, not a probability |
| XGBoost's built-in SHAP values, without the `shap` package | The same method, with nothing more to install | No ready-made charts |
| `xgboost-cpu` | 2 MB instead of a far larger download, and training takes seconds | No graphics card support |
| Keep the model out of Git, and rebuild it with one command | The same data gives the same model on the same system | A new copy must train first, and Linux gives a slightly different model |
| A model made with other clues is an error | Quietly using the rules would hide the problem | The app stops until it is trained again |
| Rescoring replaces scores in place | Deleting first let a running API fill the gap with old scores. This happened, and now has a test | One slightly longer query |

## Part 3: live feed and insights

| Decision | Why | Trade-off |
|---|---|---|
| The feed uses the same public API as any other sender | It tests the real path, not a shortcut | Slower than loading in bulk |
| Ask for updates every 5 seconds (polling) | Simple and enough for one analyst. Large systems often push updates instead | Up to 5 seconds late |
| Announce new payments instead of moving the list | Rows that jump cause wrong clicks | One extra click |
| Write the insights in SQL, not pandas | The database does the work and sends back only totals | Needs a real database to test |
| Count only the latest decision for each payment | A changed mind should not count twice | The history is not shown here |
| Group by the risk the analyst saw at the time | Scoring again later must not rewrite the past | None worth noting |
| Say "money in that fraud", not "money saved" | The app never blocks a payment, so it cannot claim savings | Sounds less impressive |
| Pretend decisions come from a separate command that can be undone | The page needs data for a demo, and real decisions stay untouched | Must be explained when shown |

**A bug this part found.** Live and bulk scoring disagreed on 60 of 200 payments. When a
receiver had no recent new senders, live scoring looked at the wrong 24 hours. An earlier test
missed it because it checked 10 payments and let the live side see later ones. The test now
checks 100 payments with only the past available. Training was not affected.

## Part 4: final test and one-command start

| Decision | Why | Trade-off |
|---|---|---|
| Commit the final test's code before running it once | Shows the test was not adjusted to suit the result | A poor result would have had to stay |
| Test the model trained on days 15-60, without retraining on days 61-75 | It is the same model as in the app and every other table | Newer data might have helped it |
| Report the drop in PR-AUC and why it happened | Hiding it would make the rest hard to trust | A less tidy story |
| "Random" is the exact average, not one draw | One draw can be lucky: it gave 5.9% where the average is 2.5% | None |
| One image for the API and dashboard | One thing to build | The dashboard carries packages it does not use |
| A one-time `setup` step that skips what exists | One command works both the first time and later | The first start takes minutes |
| The dashboard gets no database password | It should only be able to talk to the API | None |
| Ports open only on this computer, and the app runs as an ordinary user | There is no login | Others on the network cannot open it |
| A separate lock file for the image | Test tools stay out of it | Two lock files to rebuild |

## Part 5: outside data, Power BI, online demo and following the money

| Decision | Why | Trade-off |
|---|---|---|
| Test on BankSim with the same clue and training code | It is the strongest check against circular results | It lacks phones, hours and opening dates, so some clues are empty |
| Fix BankSim's training and test days before downloading it | The split cannot be chosen to suit the result | A different split might have been better |
| Power BI reads two views with its own login | Report files get passed around, so it must not see accounts or notes | One more password |
| The views and the Insights page share their SQL | Two versions of "fraud found" would soon disagree | Changing one changes both |
| The online demo builds everything at each start | Free hosts keep nothing, and no second account is needed | The first visitor waits a minute or more |
| No notes in the online demo | Strangers could leave text for each other | It hides one feature |
| Follow the money is a separate list, not part of the risk score | It needs the analyst's decisions, and mixing them in would change the tested model | One more place to look |
| Plain time and amount rules for the links, not a graph model | Easy to explain, and already useful | Misses longer or slower chains |
| Shops are left out of the links | A dishonest shop has many honest customers | Fake-shop victims are not linked |

**Was following the money worth building?** It was measured before the screen was made. See the
table in the [README](../README.md#follow-the-money).
