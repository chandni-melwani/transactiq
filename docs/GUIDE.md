# TransactIQ in plain English

One page, no background needed.

## The idea in 30 seconds

A bank gets thousands of payments a day, and a fraud analyst can check about 100. TransactIQ
puts the riskiest ones at the top and says why each looks risky. The analyst decides. In the
final test, checking 100 a day caught 72% of fraud, against 38% with simple rules.

## What happens to a payment

1. **It arrives.** Our simulator makes realistic payments, because real ones are private.
2. **It is compared with the past.** Is the amount unusual for this person? Is the receiver
   new? Is the phone new? These comparisons are called *clues*.
3. **It gets a risk from 0 to 100.** A *model*, meaning a program that learned from past
   examples, weighs the clues together.
4. **It joins the list.** The analyst sees the day's top 100, with reasons for and against.
5. **The analyst decides:** Fraud, Safe or Not sure. Every decision is kept.
6. **The money is followed.** Each confirmed fraud points to linked payments worth checking next,
   such as money the receiver quickly sent on.
7. **Insights add it up:** how much fraud, how much money, which accounts keep appearing.

## The four scams

| Scam | What happens |
|---|---|
| Account takeover | A thief gets into someone's account and sends the money out |
| Tricked victim | The real owner is fooled into paying |
| Mule account | An account receives stolen money and passes it on |
| Testing | A tiny payment to see if it works, then a large one |

## The parts

| Part | Job | Made with |
|---|---|---|
| Simulator | Makes the payments | Python |
| Model | Gives the risk | XGBoost |
| Database | Stores everything | PostgreSQL |
| API | The only door to the database | FastAPI |
| Screens | What the analyst sees | Streamlit |
| Docker | Starts it all with one command | Docker Compose |

## Questions people ask

**Why not block risky payments?** Most flagged payments are innocent. Blocking them would hurt
real people.

**Only 8% of checks were fraud. Is that bad?** Fraud is about 3 in 1,000 payments. Picking at
random, 0.3% of checks would be fraud. The model makes that about 29 times better. A perfect
list would reach 11%.

**Why not just say how accurate it is?** Calling every payment safe would be 99.7% accurate and
catch nothing. So we count how much fraud the analyst finds.

**How do you know it did not just memorise?** It learned from days 15-60 and was tested once on
days 76-90. It never sees account numbers.

**You made the data. Is that not cheating?** It is a real weakness. To limit it, we added
innocent payments that look suspicious, checked that no single rule solves it, and hid each scam
in turn. It still cannot prove the model would work on real payments.

**What went wrong along the way?** Live and bulk scoring gave different answers for some
payments, because one clue looked at the wrong 24 hours. Comparing the two found it, and a test
now guards it.

## What not to claim

- That it uses real UPI data, or works for a real bank.
- That it prevents fraud or saves money. It finds likely fraud for a person to act on.
- That risk 90 means a 90% chance of fraud.
