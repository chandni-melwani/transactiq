"""Can one simple rule solve the simulated data? If so, a model proves nothing.

The clues here are rough, and exist only for this check. The app's own clues are
built separately in Phase 2.
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from transactiq.simulator import SimConfig, Simulation, simulate
from transactiq.simulator.config import DAY, HOUR, SCAM_TYPES

# Agreed before the simulator was built. Do not move these to fit a result.
MAX_RECALL_ALL = 0.50
MAX_RECALL_ONE_SCAM = 0.80
MAX_RECALL_WHEN_PRECISE = 0.20
PRECISE = 0.50

CHECKS_PER_DAY = 100
FIRST_DAY = 15  # earlier days have too little history to compare with
LAST_DAY = 75  # days 76-90 stay unseen until the final test
NEVER = 10_000.0  # days; stands for "has not happened"


def _numbers(ids: pd.Series) -> np.ndarray:
    return ids.str[1:].astype("int64").to_numpy()


class _Events:
    """Counts and sums of past events for an account, within a time window."""

    def __init__(self, account: np.ndarray, at: np.ndarray, amount=None) -> None:
        order = np.lexsort((at, account))
        self._span = int(at.max()) + 40 * DAY
        self._key = (account * self._span + at)[order]
        value = np.ones(len(at)) if amount is None else amount
        self._total = np.concatenate([[0.0], np.cumsum(value[order])])

    def before(self, account, at, window: int | None = None) -> np.ndarray:
        """Total for events strictly before `at`, and no older than `window`."""
        begin = np.zeros_like(at) if window is None else np.maximum(at - window, 0)
        first = np.searchsorted(self._key, account * self._span + begin)
        last = np.searchsorted(self._key, account * self._span + at)
        return self._total[last] - self._total[first]


def make_clues(payments: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    """One column per clue, using only earlier payments. Input is in time order."""
    df = payments.reset_index(drop=True)
    first_midnight = df["paid_at"].iloc[0].normalize()
    at = ((df["paid_at"] - first_midnight) // pd.Timedelta(seconds=1)).to_numpy()
    amount = df["amount"].to_numpy()
    hour = df["paid_at"].dt.hour.to_numpy()
    code = pd.Series(range(len(accounts)), index=accounts["account_id"])
    sender = df["sender_id"].map(code).to_numpy()
    receiver = df["receiver_id"].map(code).to_numpy()
    category = accounts["category"].to_numpy()[receiver]
    opened = accounts["opened_on"].to_numpy()
    today = df["paid_at"].dt.tz_localize(None).dt.normalize().to_numpy()
    clues: dict[str, np.ndarray] = {}

    # The raw columns. IDs and clock digits should be useless.
    clues["amount"] = amount
    clues["hour"] = hour
    clues["minute"] = df["paid_at"].dt.minute.to_numpy()
    clues["second"] = df["paid_at"].dt.second.to_numpy()
    clues["weekday"] = df["paid_at"].dt.day_of_week.to_numpy()
    for column in ("payment_id", "sender_id", "receiver_id", "device_id"):
        clues[f"{column} number"] = _numbers(df[column])
    clues["round amount"] = (amount % 100 == 0).astype(int)
    for name in sorted(set(accounts["category"])):
        clues[f"receiver is {name}"] = (category == name).astype(int)

    # The payment against the sender's own past.
    by_sender = df.groupby("sender_id")["amount"]
    n_before = by_sender.cumcount().to_numpy()
    sum_before = by_sender.cumsum().to_numpy() - amount
    usual = np.where(n_before > 0, sum_before / np.maximum(n_before, 1), amount)
    clues["amount / sender's usual"] = amount / usual
    largest = by_sender.cummax().groupby(df["sender_id"]).shift().to_numpy()
    clues["amount / sender's largest"] = np.where(n_before > 0, amount / largest, 1.0)
    previous = by_sender.shift().to_numpy()
    clues["amount / previous amount"] = np.where(n_before > 0, amount / previous, 1.0)
    clues["times paid receiver before"] = (
        df.groupby(["sender_id", "receiver_id"]).cumcount().to_numpy()
    )
    clues["share of past payments near this hour"] = _hour_share(sender, hour)

    sent = _Events(sender, at)
    clues["sender's payments in last hour"] = sent.before(sender, at, HOUR)
    clues["sender's payments in last day"] = sent.before(sender, at, DAY)

    first_seen = df.groupby("device_id")["paid_at"].transform("min")
    phone_age = (df["paid_at"] - first_seen).dt.total_seconds().to_numpy() / DAY
    first_phone = df.groupby("sender_id")["device_id"].transform("first")
    changed = (df["device_id"] != first_phone).to_numpy()
    clues["phone age"] = np.where(changed, phone_age, NEVER)

    # A tiny payment, then a larger one.
    tiny = amount < 50
    pair = df["sender_id"] + df["receiver_id"]
    clues["days since tiny payment"] = _days_since(df["sender_id"], tiny, at)
    clues["days since tiny payment to receiver"] = _days_since(pair, tiny, at)

    # Money coming in and quickly going out.
    received = _Events(receiver, at, amount)
    got = received.before(sender, at, DAY)
    clues["received by sender in last day"] = got
    clues["share of received money sent on"] = np.where(
        got > 0, np.minimum(amount / np.maximum(got, 1), 1.5), 0
    )
    sent_sum = _Events(sender, at, amount).before(sender, at, DAY)
    clues["in and out balance in last day"] = np.where(
        got > 0, -np.abs(np.log((sent_sum + amount) / np.maximum(got, 1))), -NEVER
    )

    # The receiver.
    clues["receiver account age"] = (today - opened[receiver]) / np.timedelta64(1, "D")
    clues["sender account age"] = (today - opened[sender]) / np.timedelta64(1, "D")
    first_time = clues["times paid receiver before"] == 0
    new_sender = _Events(receiver[first_time], at[first_time])
    recent = new_sender.before(receiver, at, DAY)
    clues["receiver's new senders in last day"] = recent
    clues["receiver's jump in senders"] = recent / (1 + new_sender.before(receiver, at))
    return pd.DataFrame(clues).astype(float)


def _days_since(group: pd.Series, event: np.ndarray, at: np.ndarray) -> np.ndarray:
    when = pd.Series(np.where(event, at, np.nan))
    last = when.groupby(group).ffill().groupby(group).shift().to_numpy()
    return np.where(np.isnan(last), NEVER, (at - last) / DAY)


def _hour_share(sender: np.ndarray, hour: np.ndarray) -> np.ndarray:
    """Share of the sender's earlier payments made within an hour of this one."""
    order = np.argsort(sender, kind="stable")
    ordered = sender[order]
    one_hot = np.zeros((len(hour), 24), dtype=np.int32)
    one_hot[np.arange(len(hour)), hour[order]] = 1
    before = np.cumsum(one_hot, axis=0) - one_hot
    start = np.searchsorted(ordered, ordered)
    before -= before[start]
    rows = np.arange(len(hour))
    near = sum(before[rows, (hour[order] + shift) % 24] for shift in (-1, 0, 1))
    n_before = rows - start
    share = np.empty(len(hour))
    share[order] = np.where(n_before > 0, near / np.maximum(n_before, 1), 1.0)
    return share


def chance_checked(score: np.ndarray, day: np.ndarray, k: int) -> np.ndarray:
    """Chance that each payment is among the day's top k. Ties share it equally."""
    chance = np.zeros(len(score))
    for rows in pd.Series(day).groupby(day).indices.values():
        today = score[rows]
        if len(today) <= k:
            chance[rows] = 1.0
            continue
        cutoff = np.partition(today, -k)[-k]
        above, tied = today > cutoff, today == cutoff
        chance[rows[above]] = 1.0
        chance[rows[tied]] = (k - above.sum()) / tied.sum()
    return chance


def best_when_precise(
    score: np.ndarray, is_fraud: np.ndarray, min_precision: float
) -> tuple[float, float]:
    """Highest recall of any cut-off that is right often enough."""
    order = np.argsort(-score, kind="stable")
    caught = np.cumsum(is_fraud[order])
    last_of_tie = np.append(np.diff(score[order]) != 0, True)
    precision = caught / np.arange(1, len(score) + 1)
    good = last_of_tie & (precision >= min_precision)
    if not good.any():
        return 0.0, 0.0
    best = np.flatnonzero(good)[-1]
    return float(caught[best] / caught[-1]), float(precision[best])


def check_rules(
    sim: Simulation, first_day: int = FIRST_DAY, last_day: int = LAST_DAY
) -> pd.DataFrame:
    """Try every clue in both directions. One row per rule."""
    clues = make_clues(sim.payments, sim.accounts)
    start = sim.payments["paid_at"].iloc[0].normalize()
    day = (sim.payments["paid_at"] - start).dt.days.to_numpy() + 1
    use = (day >= first_day) & (day <= last_day)
    clues, day = clues[use], day[use]
    scam = sim.labels.loc[use, "scam_type"].to_numpy()
    is_fraud = sim.labels.loc[use, "is_fraud"].to_numpy()

    rows = []
    for name in clues.columns:
        for direction, sign in (("high", 1), ("low", -1)):
            score = sign * clues[name].to_numpy()
            chance = chance_checked(score, day, CHECKS_PER_DAY)
            recall, precision = best_when_precise(score, is_fraud, PRECISE)
            row = {
                "rule": f"{name} ({direction})",
                "recall": chance[is_fraud == 1].mean(),
                "precision": chance[is_fraud == 1].sum() / chance.sum(),
                "precise_recall": recall,
                "precise_precision": precision,
            }
            for scam_type in SCAM_TYPES:
                mine = chance[scam == scam_type]
                row[f"recall {scam_type}"] = mine.mean()
                row[f"precision {scam_type}"] = mine.sum() / chance.sum()
            rows.append(row)
    return pd.DataFrame(rows)


def summarise(rules: pd.DataFrame) -> pd.DataFrame:
    """The best rule for each check, beside its pass line."""
    checks = [("all fraud", "recall", "precision", MAX_RECALL_ALL)]
    for scam_type in SCAM_TYPES:
        columns = (f"recall {scam_type}", f"precision {scam_type}")
        checks.append((scam_type, *columns, MAX_RECALL_ONE_SCAM))
    precise = ("precise_recall", "precise_precision", MAX_RECALL_WHEN_PRECISE)
    checks.append(("precise rule", *precise))

    rows = []
    for check, recall, precision, line in checks:
        best = rules.loc[rules[recall].idxmax()]
        rows.append(
            {
                "check": check,
                "best rule": best["rule"] if best[recall] > 0 else "none",
                "recall": best[recall],
                "precision": best[precision],
                "pass line": line,
                "passes": best[recall] <= line,
            }
        )
    return pd.DataFrame(rows)


def _run(seed: int) -> tuple[int, pd.DataFrame, pd.DataFrame]:
    rules = check_rules(simulate(SimConfig(seed=seed)))
    top = rules.nlargest(8, "recall")[["rule", "recall", "precision"]]
    return seed, summarise(rules), top


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Try one-clue rules on the data")
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 8, 9])
    args = parser.parse_args(argv)

    print("UPI-style simulated data, days 15-75, 100 checks a day")
    passed = True
    with ProcessPoolExecutor(max_workers=min(3, len(args.seeds))) as pool:
        for seed, summary, top in pool.map(_run, args.seeds):
            passed &= bool(summary["passes"].all())
            print(f"\nSeed {seed}: best single rule for each check")
            print(summary.to_string(index=False, float_format="{:.3f}".format))
            print("\nTop rules for all fraud")
            print(top.to_string(index=False, float_format="{:.3f}".format))
    print("\nPASS" if passed else "\nFAIL: one rule is too strong")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
