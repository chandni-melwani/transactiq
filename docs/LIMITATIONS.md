# Limitations

Known weak points, stated plainly. Update this file in every phase.

## Data

- No real UPI data is used. No result here predicts real-world performance.
- PaySim is a case study only. The rule `amount == oldbalanceOrg` catches about 98% of its
  fraud in the train and validation days with no false alarms, so a high score there proves
  little.
- In PaySim, `hour` is largely an effect of the simulator.
- PaySim's balance columns may make models look better than they are. Results are shown with
  and without them.

## Simulator

- We wrote both the scams and the coming detector, so good results can be circular. Hiding
  one scam type helps to check this. The test on public data is still to do.
- Fraud rate (about 0.3%), scam counts and lookalike counts are our assumptions. The rate is
  probably higher than in real life, so that there are enough scams to learn from.
- Only average amounts and the share going to merchants were compared with published UPI
  figures. Those came from secondary reports, not from NPCI directly.
- Testing scams look like the easiest to catch. In a throwaway model on the validation days,
  92% of them reached the top 100, against 67% of tricked-victim payments.
- There are no balances, salaries, refunds, declined payments or cash withdrawals. A mule who
  takes cash out is invisible.
- Limits are simplified: 1 lakh rupees for a payment, 5 lakh for hospitals and education, and
  5,000 in total for 24 hours after a new phone. Daily limits are not modelled.
- Labels are perfect and instant. Real fraud is reported late, and some is never reported.
- People do not change habits after being scammed, and scammers do not adapt.
- IDs hold no pattern, but the same mule appears many times. A model given IDs could memorise
  accounts, so IDs must not be model inputs.
- The same seed gives the same data only with the same NumPy version, which is pinned.

## Single-rule check

- It tries one clue at a time, not pairs.
- It covers days 15-75. Days 1-14 have too little history. Days 76-90 have not been scored by
  any rule or model, though their fraud counts were printed while building the simulator.
- CI runs it on one seed. Three seeds are run by hand.

## App

- The simple rule score catches 28-36% of fraud in the top 100 (days 15-75, three seeds). Its
  points are judgement. They were not tuned on the labels.
- There is no login, so decisions do not say who made them. Run it on one computer only.
- Tables are created automatically, without migrations. Changing a table means rebuilding it.
- Each live payment reloads the history of both accounts. That is fine at this size, but a
  large system would keep running totals.
- A payment that arrives late does not change scores already given to later payments.
- New payments are checked for every 5 seconds. The list itself changes only when the analyst
  asks, so rows do not move while being read.
- The live feed sends one payment at a time, about 3 a second at most on this laptop.
- The Insights page counts decisions, and only the top 100 are normally checked. Fraud below
  that is not counted, so it is "fraud found", not all fraud.
- It shows money identified as fraud, not money saved. TransactIQ never blocks a payment.
- Demo decisions are made from the simulator's answers. They say nothing about the model.
- "Related" payments share an account or phone directly.
- Follow the money looks one step past each confirmed fraud. Later steps appear only as the
  analyst confirms more. About 9 in 10 payments it lists are innocent.
- Its time and amount limits were chosen after looking at days 61-75 of one simulated world. Two
  other worlds agree, but all three come from our own simulator, where we decided how mules move
  money. It assumes the analyst recognises every fraud in the top 100. It was not part of the
  final test.
- The API trusts its callers. Anyone who can reach it can add payments and decisions.

## Evaluation

- **The PaySim test days are not fully unseen.** The exploration notebooks (01 and 02)
  looked at all days, including the test days, before features were chosen. Notebook 03 also
  charts fraud counts for all days. No model has scored the test days. The line in notebook
  03, "The test set has not been used", is true only in that narrower sense.
- For PaySim, only one baseline model (logistic regression) exists, measured on the validation
  days.

## Model

- It learned from our own simulator, so its score says the method works on this data. It does
  not say how it would do on real payments.
- The validation days have been looked at, and the simulator and clues were built by people who
  knew the scams. The final test on days 76-90 was
  run once, after every choice was made.
- Before that, while trying the live feed, 378 payments from day 76 were scored by mistake. They
  were removed, and their answers were not looked at or compared with the scores.
- After the final test, the "random" row was changed from one random draw to the exact average.
  The model and its numbers did not change.
- In the final test PR-AUC was half its practice value. The [model card](MODEL_CARD.md) explains.
- With about 200 scam payments in the validation days, results for one scam type can move by
  several points by luck.
- A scam type missing from training is caught much less often. For mule accounts the model is
  then barely better than the rules.
- The risk shown (0-100) is a ranking, not a chance of fraud. 50 means "riskier than about 97.5%
  of training payments".
- Reasons use SHAP values. They show what moved the score, not what caused the fraud.
- Nothing retrains the model or warns when payments change over time.
- Tree models cannot be told "I don't know". An unfamiliar payment still gets a confident score.

## Not finished yet

- The test on outside public data is written, but the data has not been downloaded.
- The Power BI data is ready and tested. The report itself has not been built, and the guide's
  clicks have not been tried in Power BI Desktop.
- The online demo was tested in a container with similar limits, not on the real host.

## Online demo

- It is a small copy with its own model, trained on 500 people, so the main results do not apply.
- All visitors share it, and it starts again from nothing after sleeping.

## Docker

- The image is about 1.2 GB, mostly scientific Python packages.
- It is set up for one computer: no HTTPS, no login and no backups.
- Changing `POSTGRES_PASSWORD` after the first start does not change the saved database's
  password.

## Repo safety

- Hooks run only where `pre-commit install` was run, and `git commit --no-verify` skips them.
- CI does not scan for secrets. GitHub secret scanning with push protection is the backup,
  and the owner must turn it on in the repository settings.
- Scanners look for known patterns. They can miss a plain password.
- Notebook code is not linted or run in CI.
- Notebook installs fix the main packages, but the packages those depend on may differ.
- SonarCloud's gate on `main` stays red until the owner accepts its lock-file warning.
- Nothing checks that `requirements-dev.lock` was rebuilt after `requirements-dev.txt` changed.
- CI runs on Linux only. Windows is checked by hand.
