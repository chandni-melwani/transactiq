"""Follows the money from payments an analyst marked as fraud.

A scammer's money usually lands in a mule account: someone else's account, used to move
it on. So each confirmed fraud points to two kinds of payment worth checking next:

- money the receiver sent on within a day, close to the amount that arrived
- other payments into the same account within three days, perhaps from other victims

The list is separate from the daily top 100 and never changes a risk score.
Run this file to measure whether it finds fraud that the top 100 missed.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta

import pandas as pd
from sqlalchemy import Engine

from transactiq.store import CHECKS_PER_DAY, LATEST_DECISIONS, _rows

SENT_ON_HOURS = 24
SENT_ON_SHARE = (0.2, 1.05)  # of the fraud amount
SAME_RECEIVER_HOURS = 72
PERIOD_DAYS = 14  # follow fraud from the last two weeks
SHOWN = 100
COLUMNS = ["payment_id", "why", "hours", "share", "from_payment"]


def linked_payments(payments: pd.DataFrame, fraud: pd.DataFrame) -> pd.DataFrame:
    """Payments linked to confirmed fraud, each once, with its closest link.

    `hours` is the time since the fraud payment, and negative before it.
    """
    source = fraud[["payment_id", "receiver_id", "paid_at", "amount"]].rename(
        columns={
            "payment_id": "from_payment",
            "receiver_id": "account",
            "paid_at": "fraud_at",
            "amount": "fraud_amount",
        }
    )
    sent = _joined(payments, source, "sender_id")
    low, high = SENT_ON_SHARE
    sent = sent[
        (sent["hours"] > 0)
        & (sent["hours"] <= SENT_ON_HOURS)
        & sent["share"].between(low, high)
    ]
    same = _joined(payments, source, "receiver_id")
    same = same[same["hours"].abs() <= SAME_RECEIVER_HOURS]
    found = pd.concat([sent.assign(why="sent_on"), same.assign(why="same_receiver")])
    found = found[~found["payment_id"].isin(fraud["payment_id"])]
    found = found.sort_values("hours", key=abs, kind="stable")
    found = found.sort_values("why", ascending=False, kind="stable")  # sent_on first
    return found.drop_duplicates("payment_id")[COLUMNS].reset_index(drop=True)


def _joined(payments: pd.DataFrame, source: pd.DataFrame, side: str) -> pd.DataFrame:
    """Each fraud payment beside every payment its receiver sent or received."""
    both = payments.merge(source, left_on=side, right_on="account")
    both["hours"] = (both["paid_at"] - both["fraud_at"]).dt.total_seconds() / 3600
    both["share"] = both["amount"] / both["fraud_amount"]
    return both


def follow_up(engine: Engine) -> dict:
    """What to check next, the accounts behind it, and how the money moved."""
    fraud = _rows(
        engine,
        f"""
        WITH latest AS ({LATEST_DECISIONS})
        SELECT p.payment_id, p.paid_at, p.sender_id, p.receiver_id,
               p.amount::float8 AS amount
        FROM latest d JOIN payments p USING (payment_id)
        JOIN accounts a ON a.account_id = p.receiver_id AND a.kind = 'person'
        WHERE d.decision = 'fraud' AND p.paid_at >
              (SELECT max(paid_at) FROM payments) - make_interval(days => :days)
        """,
        days=PERIOD_DAYS,
    )
    if not fraud:
        return {"payments": [], "accounts": [], "flows": []}
    nearby = _rows(
        engine,
        f"""
        WITH latest AS ({LATEST_DECISIONS})
        SELECT p.payment_id, p.paid_at, p.sender_id, p.receiver_id,
               p.amount::float8 AS amount, s.score, a.category AS receiver_category
        FROM payments p JOIN accounts a ON a.account_id = p.receiver_id
        LEFT JOIN scores s USING (payment_id) LEFT JOIN latest d USING (payment_id)
        WHERE d.decision IS NULL AND p.paid_at >= :begin
          AND (p.sender_id = ANY(:accounts) OR p.receiver_id = ANY(:accounts))
        """,
        accounts=sorted({row["receiver_id"] for row in fraud}),
        begin=min(row["paid_at"] for row in fraud)
        - timedelta(hours=SAME_RECEIVER_HOURS),
    )
    fraud = pd.DataFrame(fraud)
    linked = pd.DataFrame()
    if nearby:
        nearby = pd.DataFrame(nearby)
        linked = linked_payments(nearby, fraud).merge(nearby, on="payment_id")
        linked["first"] = linked["why"] == "sent_on"
        linked = linked.sort_values(["first", "score"], ascending=False).head(SHOWN)
    payments = [
        {name: row[name] for name in ("payment_id", "paid_at", "amount")}
        | {"sender_id": row["sender_id"], "receiver_id": row["receiver_id"]}
        | {"receiver_category": row["receiver_category"], "why": _explain(row)}
        | {"score": None if pd.isna(row["score"]) else row["score"]}
        for row in linked.to_dict("records")
    ]
    accounts = (
        fraud.groupby("receiver_id")
        .agg(
            fraud=("payment_id", "size"),
            amount=("amount", "sum"),
            senders=("sender_id", "nunique"),
        )
        .sort_values(["fraud", "amount"], ascending=False)
        .rename_axis("account_id")
        .reset_index()
    )
    flow = ["payment_id", "sender_id", "receiver_id", "amount"]
    flows = [row | {"kind": "fraud"} for row in fraud[flow].to_dict("records")]
    flows += [{k: row[k] for k in flow} | {"kind": "to_check"} for row in payments]
    return {
        "payments": payments,
        "accounts": accounts.to_dict("records"),
        "flows": flows,
    }


def _explain(row: dict) -> str:
    gap = _how_long(abs(row["hours"]))
    if row["why"] == "sent_on":
        return f"Sent on {row['share']:.0%} of fraud money {gap} later"
    order = "after" if row["hours"] > 0 else "before"
    return f"Paid {gap} {order} fraud, to the same account"


def _how_long(hours: float) -> str:
    if hours < 1:
        return "under an hour"
    number, unit = (hours, "hour") if hours < 48 else (hours / 24, "day")
    return f"{number:.0f} {unit}{'' if round(number) == 1 else 's'}"


# --- does it help? --------------------------------------------------------


def measure_trail(
    payments: pd.DataFrame, accounts: pd.DataFrame, scored: pd.DataFrame
) -> dict:
    """Compare following the money with simply checking more of the model's list.

    `scored` has payment_id, day, is_fraud and score. The analyst is assumed to check
    each day's top 100 and recognise every fraud in it.
    """
    table = payments.merge(scored, on="payment_id")
    table = table.sort_values(["score", "amount"], ascending=False, kind="stable")
    place = table.groupby("day").cumcount() + 1
    top, rest = table[place <= CHECKS_PER_DAY], table[place > CHECKS_PER_DAY]
    people = set(accounts.loc[accounts["kind"] == "person", "account_id"])
    confirmed = top[(top["is_fraud"] == 1) & top["receiver_id"].isin(people)]
    links = linked_payments(table, confirmed)
    extra = rest[rest["payment_id"].isin(links["payment_id"])]
    deeper = rest.loc[place[rest.index].sort_values(kind="stable").index]
    return {
        "days": table["day"].nunique(),
        "all_fraud": int(table["is_fraud"].sum()),
        "in_top_100": int(top["is_fraud"].sum()),
        "extra_checks": len(extra),
        "found_by_trail": int(extra["is_fraud"].sum()),
        "found_by_checking_more": int(deeper.head(len(extra))["is_fraud"].sum()),
    }


def _one_world(seed: int) -> dict:
    from transactiq.model import MODEL_DIR, ModelScorer
    from transactiq.simulator import SimConfig, simulate
    from transactiq.split import TRAIN_DAYS, VALIDATION_DAYS
    from transactiq.train import make_table

    world = simulate(SimConfig(seed=seed))
    table = make_table(world.payments, world.accounts, world.labels)
    table = table.days(TRAIN_DAYS + 1, VALIDATION_DAYS)
    scored = table.labels[["day", "is_fraud"]].assign(
        payment_id=world.payments.loc[table.clues.index, "payment_id"],
        score=ModelScorer.load(MODEL_DIR).margin(table.clues),
    )
    return {"seed": seed} | measure_trail(world.payments, world.accounts, scored)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Does following the money help?")
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 8, 9])
    args = parser.parse_args(argv)
    with ProcessPoolExecutor(max_workers=2) as pool:
        results = pd.DataFrame(pool.map(_one_world, args.seeds))
    print("Days 61-75 of UPI-style simulated data. The model learned on seed 7.\n")
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
