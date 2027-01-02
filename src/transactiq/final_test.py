"""The final test: the saved model on days 76-90, which nothing has learned from.

Meant to be run once, after every choice has been made. Running it again and changing
the model in between would turn it into ordinary practice data.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from transactiq.evaluate import measure, per_day, recall_gain_range
from transactiq.model import MODEL_DIR, ModelScorer
from transactiq.rules import rule_score
from transactiq.split import VALIDATION_DAYS
from transactiq.train import make_table, read_data

LAST_DAY = 90


def final_results(
    model: ModelScorer, payments: pd.DataFrame, accounts: pd.DataFrame, labels
) -> tuple[pd.DataFrame, pd.DataFrame, tuple[float, float, float]]:
    """Totals for the model and simpler choices, the daily counts, and the gain."""
    table = make_table(payments, accounts, labels, last_day=LAST_DAY)
    test = table.days(VALIDATION_DAYS + 1, LAST_DAY)
    rules, ours = rule_score(test.clues), model.margin(test.clues)
    scores = {
        "random order": np.zeros(len(test.labels)),  # ties give the exact average
        "amount above usual": test.clues["amount_vs_usual"],
        "simple rules": rules,
        "XGBoost model": ours,
        "best possible": test.is_fraud,
    }
    totals = pd.DataFrame({k: measure(v, test.labels) for k, v in scores.items()}).T
    days = per_day(ours, test.labels).rename(columns={"caught": "model"})
    days["rules"] = per_day(rules, test.labels)["caught"]
    return totals, days, recall_gain_range(ours, rules, test.labels)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the final test once")
    parser.add_argument("--data", type=Path, default=Path("data/simulated"))
    parser.add_argument("--model", type=Path, default=MODEL_DIR)
    args = parser.parse_args(argv)
    if not (args.data / "payments.csv").exists():
        parser.error(f"No data in {args.data}. Run: python -m transactiq.simulator")
    if not (args.model / "about.json").exists():
        parser.error("No model yet. Run: python -m transactiq.train")

    model = ModelScorer.load(args.model)
    totals, days, gain = final_results(model, *read_data(args.data))
    about = json.loads((args.model / "about.json").read_text(encoding="utf-8"))
    before = about["validation"]["XGBoost model"]
    show = "{:.3f}".format
    print(f"UPI-style simulated data. {model.name} on days 76-90, never used before.\n")
    print(totals.to_string(float_format=show))
    print(
        "\nExtra fraud caught over simple rules: "
        f"{gain[0] * 100:.0f} percentage points (95% range "
        f"{gain[1] * 100:.0f} to {gain[2] * 100:.0f})"
    )
    print(
        f"On days 61-75 the model had recall {before['recall']:.3f} and "
        f"PR-AUC {before['pr_auc']:.3f}"
    )
    print("\nFraud and fraud caught each day:")
    print(days.to_string(float_format="{:.1f}".format))


if __name__ == "__main__":
    main()
