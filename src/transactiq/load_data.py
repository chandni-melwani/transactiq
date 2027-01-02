"""Loads the simulated data: read it, check it, save it, score it.

This is a small ETL pipeline (extract, transform, load). Running it twice adds
nothing the second time.
"""

import argparse
from pathlib import Path

import pandas as pd

from transactiq.database import connect
from transactiq.scoring import get_scorer
from transactiq.settings import get_settings
from transactiq.store import (
    LARGEST_AMOUNT,
    PAYMENT_COLUMNS,
    save_accounts,
    save_payments,
    score_everything,
    scored_by_others,
)


def check_payments(
    payments: pd.DataFrame, accounts: set[str]
) -> tuple[pd.DataFrame, pd.Series]:
    """Split off bad rows. Returns the good rows, and a reason for each bad one."""
    amount = pd.to_numeric(payments["amount"], errors="coerce")
    paid_at = pd.to_datetime(payments["paid_at"], errors="coerce", utc=True)
    checks = {
        "missing value": payments[PAYMENT_COLUMNS].isna().any(axis=1),
        "bad time": paid_at.isna(),
        "amount is not positive": ~(amount.round(2) > 0),
        "amount is too large": amount > LARGEST_AMOUNT,
        "repeated payment ID": payments["payment_id"].duplicated(),
        "pays itself": payments["sender_id"] == payments["receiver_id"],
        "unknown account": ~(
            payments["sender_id"].isin(accounts)
            & payments["receiver_id"].isin(accounts)
        ),
    }
    reason = pd.Series(pd.NA, index=payments.index, dtype="string")
    for name, bad in checks.items():
        reason = reason.mask(reason.isna() & bad, name)
    good = payments.assign(amount=amount, paid_at=paid_at)[reason.isna()]
    return good[PAYMENT_COLUMNS], reason.dropna()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Load UPI-style simulated data")
    parser.add_argument("--data", type=Path, default=Path("data/simulated"))
    parser.add_argument(
        "--until-day",
        type=int,
        default=75,
        help="later days are kept back for the live feed and the final test",
    )
    parser.add_argument(
        "--rescore", action="store_true", help="score every payment again"
    )
    args = parser.parse_args(argv)
    if not (args.data / "payments.csv").exists():
        parser.error(f"No data in {args.data}. Run: python -m transactiq.simulator")

    accounts = pd.read_csv(args.data / "accounts.csv")
    payments = pd.read_csv(args.data / "payments.csv")
    good, bad = check_payments(payments, set(accounts["account_id"]))
    print(f"Checked {len(payments):,} payments: {len(bad):,} rejected")
    if len(bad):
        print(bad.value_counts().to_string())
    start = good["paid_at"].min().tz_convert("Asia/Kolkata").normalize()
    good = good[good["paid_at"] < start + pd.Timedelta(days=args.until_day)]

    engine = connect(get_settings().database_url())
    print(f"Added {save_accounts(engine, accounts):,} accounts")
    print(f"Added {save_payments(engine, good):,} payments")
    scorer = get_scorer()
    # Risks from two models cannot share a list, so a new model scores everything again.
    replace = args.rescore or scored_by_others(engine, scorer)
    scored = score_everything(engine, scorer, replace=replace)
    print(f"Scored {scored:,} payments with {scorer.name}")


if __name__ == "__main__":
    main()
