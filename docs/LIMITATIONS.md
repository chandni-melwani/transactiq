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

## Evaluation

- **The PaySim test days are not fully unseen.** The exploration notebooks (01 and 02)
  looked at all days, including the test days, before features were chosen. Notebook 03 also
  charts fraud counts for all days. No model has scored the test days. The line in notebook
  03, "The test set has not been used", is true only in that narrower sense.
- Only one baseline model (logistic regression) exists, measured on the validation days.

## Not built yet

- There is no simulator, database, API, dashboard, explanations or live feed.

## Repo safety

- Hooks run only where `pre-commit install` was run, and `git commit --no-verify` skips them.
- CI does not scan for secrets. GitHub secret scanning with push protection is the backup,
  and the owner must turn it on in the repository settings.
- Scanners look for known patterns. They can miss a plain password.
- Notebook code is not linted or run in CI.
- Only CI installs from the lock file. Local and notebook installs fix the main packages, but
  the packages those depend on may differ.
- Nothing checks that `requirements-dev.lock` was rebuilt after `requirements-dev.txt` changed.
- CI runs on Linux only. Windows is checked by hand.
