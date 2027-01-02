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

- We wrote both the scams and the coming detector, so good results can be circular. Phase 4
  hides one scam type and tests on public data.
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

- It tries one clue at a time, not pairs, using rough clues written only for this check.
- It covers days 15-75. Days 1-14 have too little history. Days 76-90 have not been scored by
  any rule or model, though their fraud counts were printed while building the simulator.
- CI runs it on one seed. Three seeds are run by hand.

## Evaluation

- **The PaySim test days are not fully unseen.** The exploration notebooks (01 and 02)
  looked at all days, including the test days, before features were chosen. Notebook 03 also
  charts fraud counts for all days. No model has scored the test days. The line in notebook
  03, "The test set has not been used", is true only in that narrower sense.
- Only one baseline model (logistic regression) exists, measured on the validation days.

## Not built yet

- There is no database, API, dashboard, explanations or live feed.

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
