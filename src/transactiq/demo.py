"""Fills in past decisions, so the Insights page has something to show in a demo.

A pretend analyst works through each day's top 100 and is usually right. It uses the
simulator's answers, so nothing it produces says how good the model is.
"""

import argparse
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import Engine, text

from transactiq.database import connect
from transactiq.settings import get_settings
from transactiq.store import add_decision, days, to_check

NOTE = "Demo decision, made by a script"
CHOICES = ["fraud", "safe", "not_sure"]
IF_FRAUD = [0.90, 0.06, 0.04]
IF_INNOCENT = [0.02, 0.95, 0.03]


def decide_past_days(engine: Engine, fraud_ids: set[str], n_days: int) -> int:
    """Decide on the days before the newest one, which is left for the analyst."""
    rng = np.random.default_rng(0)
    newest = days(engine)[0]["day"]
    made = 0
    for back in range(n_days, 0, -1):
        for row in to_check(engine, newest - timedelta(days=back)):
            odds = IF_FRAUD if row["payment_id"] in fraud_ids else IF_INNOCENT
            decision = rng.choice(CHOICES, p=odds)
            made += add_decision(engine, row["payment_id"], str(decision), NOTE)
    return made


def remove(engine: Engine) -> int:
    """Remove only the decisions this script made."""
    sql = text("DELETE FROM decisions WHERE note = :note")
    with engine.begin() as connection:
        return connection.execute(sql, {"note": NOTE}).rowcount


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Add pretend decisions for a demo")
    parser.add_argument("--data", type=Path, default=Path("data/simulated"))
    parser.add_argument("--days", type=int, default=28)
    parser.add_argument("--remove", action="store_true", help="take them out again")
    args = parser.parse_args(argv)

    engine = connect(get_settings().database_url())
    if args.remove:
        print(f"Removed {remove(engine):,} demo decisions")
        return
    if not (args.data / "labels.csv").exists():
        parser.error(f"No data in {args.data}. Run: python -m transactiq.simulator")
    if not days(engine):
        parser.error("No payments yet. Run: python -m transactiq.load_data")
    labels = pd.read_csv(args.data / "labels.csv")
    fraud_ids = set(labels.loc[labels["is_fraud"] == 1, "payment_id"])
    print(f"Added {decide_past_days(engine, fraud_ids, args.days):,} demo decisions")


if __name__ == "__main__":
    main()
