# Model card

A short fact sheet about the model, in the format most teams use.

## What it is

- **Model:** XGBoost, about 190 small decision trees. Name: `model-dce33ded`.
- **Input:** 21 clues about a payment, such as its amount against the sender's usual amount.
  The clues use only payments made earlier. IDs are never used.
- **Output:** a risk from 0 to 100. It is a ranking, not a chance of fraud.
- **Made by:** `python -m transactiq.train`. On Windows, the same data gives the same model every time.
  Linux, including Docker, gives a slightly different one. See "Known weak points".

## What it is for

It puts a day's payments in order, so a fraud analyst who can check about 100 sees the riskiest
first. A person makes every decision.

**Not for:** blocking payments, judging a person, or any real payment system. It has only seen
UPI-style simulated data.

## Data

Simulated payments by 2,000 people over 90 days. About 0.3% are fraud, of four types.

| Days | Used for |
|---|---|
| 1-14 | History only |
| 15-60 | Training. Settings were chosen on days 46-60 |
| 61-75 | Comparing models while building |
| 76-90 | The final test, run once |

## Final test

The code for this test was committed before it was run. 100 payments are checked a day.

| Order of checking | Fraud caught | Checks that were fraud | PR-AUC |
|---|---|---|---|
| Random (average) | 2.5% | 0.3% | 0.003 |
| Largest amount against usual | 22% | 2.5% | 0.018 |
| Simple rules | 38% | 4.3% | 0.055 |
| **Model** | **72%** | **8.2%** | **0.231** |
| Best possible | 100% | 11.3% | 1.000 |

The model caught 34 percentage points more fraud than the rules (95% range 27 to 42). It beat
or matched the rules on 14 of the 15 days.

| Scam | Rules | Model |
|---|---|---|
| Account takeover | 41% | 91% |
| Testing | 26% | 91% |
| Mule account | 50% | 63% |
| Tricked victim | 23% | 56% |

**What got worse.** On days 61-75 the model caught 76% with a PR-AUC of 0.468. The share caught
in the top 100 held up, but PR-AUC halved. The very top of the list became less exact: 31% of
each day's top 10 were fraud, down from 51%. More innocent lookalikes, such as group
collections and hospital bills on a new phone, were ranked there. A number from practice days is
usually too hopeful, which is why the last days were kept back.

## Other checks

- **A scam it never saw.** With one scam type hidden in training, it still beat the rules, but
  caught less. For mule accounts it was barely better (38% against 33%).
- **Other simulated people.** Without retraining it caught 71% and 81% of fraud in two new
  simulated groups, against 29% and 43% for the rules. This used days 61-75.
- **Public data made by someone else:** not done yet.

## Known weak points

- About 9 in 10 checks are still innocent payments. Fraud is rare, so even a perfect list would
  be about 89% innocent.
- Tricked victims are hardest, because the real owner makes the payment on their own phone.
- We wrote both the scams and the clues, so real results would probably be lower.
- It has not been checked for fairness. The data has no age, gender or place to check with.
  People with new accounts or unusual hours are flagged more.
- The tested model was trained on Windows. Docker trains its own, because XGBoost picks random
  samples differently on Linux. On days 61-75 that one caught 77% against 76%. It has not had
  the final test.
- Nothing retrains it or warns when behaviour changes.

More in [LIMITATIONS.md](LIMITATIONS.md).
