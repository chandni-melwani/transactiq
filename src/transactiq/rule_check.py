"""Can one simple rule solve the simulated data? If so, a model proves nothing."""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from transactiq.clues import build_clues
from transactiq.simulator import SimConfig, Simulation, simulate
from transactiq.simulator.config import SCAM_TYPES

# Agreed before the simulator was built. Do not move these to fit a result.
MAX_RECALL_ALL = 0.50
MAX_RECALL_ONE_SCAM = 0.80
MAX_RECALL_WHEN_PRECISE = 0.20
PRECISE = 0.50

CHECKS_PER_DAY = 100
FIRST_DAY = 15  # earlier days have too little history to compare with
LAST_DAY = 75  # days 76-90 stay unseen until the final test


def rule_inputs(payments: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    """Every clue the app uses, plus the raw columns as they are."""
    clues = build_clues(payments, accounts)
    paid_at = payments["paid_at"].dt
    category = payments["receiver_id"].map(accounts.set_index("account_id")["category"])
    raw = {
        "hour": paid_at.hour,
        "weekday": paid_at.day_of_week,
        "round_amount": payments["amount"] % 100 == 0,
        # These should be useless. If one works, the simulator leaks the answer.
        "minute": paid_at.minute,
        "second": paid_at.second,
    }
    for column in ("payment_id", "sender_id", "receiver_id", "device_id"):
        raw[f"{column}_number"] = payments[column].str[1:].astype("int64")
    for name in sorted(set(accounts["category"])):
        raw[f"receiver_is_{name}"] = category == name
    return pd.concat([clues, pd.DataFrame(raw).astype(float)], axis=1)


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
    clues = rule_inputs(sim.payments, sim.accounts)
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
