"""The same method on BankSim: simulated bank payments that we did not make.

Our own simulator and clues were written by the same people, so a good result there can
be circular. Here the clue code and the training code are unchanged and only the data is
new. The days below were fixed before the data was downloaded.

BankSim has no time of day, no phones and no account opening dates, so clues about those
say nothing here. Every merchant and customer starts with an empty past on day 1.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from transactiq.evaluate import measure, recall_gain_range
from transactiq.model import choose_settings, fit
from transactiq.rules import rule_score
from transactiq.train import Table, logistic_scores, make_table

FILE = Path("data/raw/bs140513_032310.csv")
START = pd.Timestamp("2026-01-01 12:00", tz="Asia/Kolkata")  # any date would do
SETTINGS_LAST_DAY, TRAIN_LAST_DAY, LAST_DAY = 90, 120, 180
SCAM = "fraud"


def read_banksim(path: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Payments, accounts and labels in the shape the rest of the code expects."""
    raw = pd.read_csv(path, quotechar="'")
    count = len(raw)
    payments = pd.DataFrame(
        {
            # Within a day the file's own order is the only order there is.
            "payment_id": [f"P{row:07d}" for row in range(count)],
            "paid_at": START + pd.to_timedelta(raw["step"], unit="D"),
            "sender_id": raw["customer"],
            "receiver_id": raw["merchant"],
            "amount": raw["amount"].astype(float),
            "device_id": "unknown",
        }
    )
    free = payments["amount"] <= 0
    payments = payments[~free].reset_index(drop=True)
    fraud = raw.loc[~free, "fraud"].to_numpy()
    people = pd.DataFrame({"account_id": sorted(set(payments["sender_id"]))})
    shops = pd.DataFrame({"account_id": sorted(set(payments["receiver_id"]))})
    accounts = pd.concat(
        [people.assign(kind="person"), shops.assign(kind="merchant")],
        ignore_index=True,
    )
    accounts["category"] = accounts["kind"]
    accounts["opened_on"] = pd.Timestamp("2020-01-01")
    labels = pd.DataFrame(
        {
            "payment_id": payments["payment_id"],
            "is_fraud": fraud,
            "scam_type": np.where(fraud == 1, SCAM, "none"),
        }
    )
    return payments, accounts, labels


def compare(table: Table) -> tuple[pd.DataFrame, tuple[float, float, float], dict]:
    """Train on the early days, then measure every choice once on the later ones."""
    train = table.days(1, TRAIN_LAST_DAY)
    test = table.days(TRAIN_LAST_DAY + 1, LAST_DAY)
    earlier = (train.labels["day"] <= SETTINGS_LAST_DAY).to_numpy()
    settings, rounds = choose_settings(train.clues, train.is_fraud, earlier)
    model = fit(train.clues, train.is_fraud, settings, rounds)
    rules, ours = rule_score(test.clues), model.margin(test.clues)
    scores = {
        "random order": np.zeros(len(test.labels)),
        "largest amount": test.clues["amount"],
        "amount above usual": test.clues["amount_vs_usual"],
        "simple rules": rules,
        "logistic regression": logistic_scores(train, test),
        "XGBoost model": ours,
        "best possible": test.is_fraud,
    }
    rows = {name: measure(score, test.labels) for name, score in scores.items()}
    totals = pd.DataFrame(rows).T[["pr_auc", "precision", "recall"]]
    gain = recall_gain_range(ours, rules, test.labels)
    return totals, gain, settings | {"rounds": rounds}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Try the method on BankSim")
    parser.add_argument("--file", type=Path, default=FILE)
    args = parser.parse_args(argv)
    if not args.file.exists():
        parser.error(f"{args.file} is missing. See data/README.md to download it")

    payments, accounts, labels = read_banksim(args.file)
    table = make_table(payments, accounts, labels, last_day=LAST_DAY)
    totals, gain, settings = compare(table)
    print(f"BankSim, {len(payments):,} payments, {labels['is_fraud'].mean():.2%} fraud")
    print(f"Trained on days 15-{TRAIN_LAST_DAY} with {settings}")
    print(f"Measured on days {TRAIN_LAST_DAY + 1}-{LAST_DAY}, 100 checks a day\n")
    print(totals.to_string(float_format="{:.3f}".format))
    print(
        "\nExtra fraud caught by the model over simple rules: "
        f"{gain[0] * 100:.0f} percentage points (95% range "
        f"{gain[1] * 100:.0f} to {gain[2] * 100:.0f})"
    )


if __name__ == "__main__":
    main()
