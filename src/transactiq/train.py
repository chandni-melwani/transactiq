"""Trains the model and compares it with simpler choices.

Days 1-14 have too little history, 15-60 are for training and 61-75 for validation.
Days 76-90 are the final test. They are dropped here before anything is worked out.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import QuantileTransformer

from transactiq.clues import build_clues
from transactiq.evaluate import measure, recall_gain_range
from transactiq.model import MODEL_DIR, ModelScorer, choose_settings, fit
from transactiq.rules import rule_score
from transactiq.simulator import SimConfig, simulate
from transactiq.simulator.config import SCAM_TYPES
from transactiq.split import FIRST_DAY, TRAIN_DAYS, VALIDATION_DAYS, day_number

SETTINGS_LAST_DAY = 45  # within training: settings are chosen on days 46-60


@dataclass
class Table:
    clues: pd.DataFrame
    labels: pd.DataFrame  # day, is_fraud, scam_type

    def days(self, first: int, last: int) -> "Table":
        rows = self.labels["day"].between(first, last)
        return Table(self.clues[rows], self.labels[rows])

    def without(self, scam: str) -> "Table":
        rows = self.labels["scam_type"] != scam
        return Table(self.clues[rows], self.labels[rows])

    @property
    def is_fraud(self) -> np.ndarray:
        return self.labels["is_fraud"].to_numpy()


def make_table(
    payments: pd.DataFrame,
    accounts: pd.DataFrame,
    labels: pd.DataFrame,
    last_day: int = VALIDATION_DAYS,
) -> Table:
    """Clues beside the answers, for days 15 to `last_day`. Later days are dropped."""
    day = day_number(payments["paid_at"])
    payments, day = payments[day <= last_day], day[day <= last_day]
    clues = build_clues(payments, accounts)
    answers = payments[["payment_id"]].merge(
        labels[["payment_id", "is_fraud", "scam_type"]],
        on="payment_id",
        how="left",
        validate="one_to_one",
    )
    answers = answers.set_axis(payments.index).assign(day=day)
    return Table(clues, answers).days(FIRST_DAY, last_day)


def train_model(table: Table) -> tuple[ModelScorer, dict]:
    """Choose settings within the training days, then train on all of them."""
    train = table.days(FIRST_DAY, TRAIN_DAYS)
    earlier = (train.labels["day"] <= SETTINGS_LAST_DAY).to_numpy()
    settings, rounds = choose_settings(train.clues, train.is_fraud, earlier)
    return fit(train.clues, train.is_fraud, settings, rounds), settings | {
        "rounds": rounds
    }


def logistic_scores(train: Table, test: Table) -> np.ndarray:
    """A simpler model: one weight per clue."""
    model = make_pipeline(
        QuantileTransformer(output_distribution="normal", random_state=0),
        LogisticRegression(C=0.1, max_iter=1_000),
    )
    model.fit(train.clues, train.is_fraud)
    return model.predict_proba(test.clues)[:, 1]


def compare(table: Table, model: ModelScorer) -> tuple[pd.DataFrame, tuple]:
    """The model beside simpler choices, on the validation days."""
    train = table.days(FIRST_DAY, TRAIN_DAYS)
    valid = table.days(TRAIN_DAYS + 1, VALIDATION_DAYS)
    rules = rule_score(valid.clues)
    scores = {
        "random order": np.zeros(len(valid.labels)),  # ties give the exact average
        "amount above usual": valid.clues["amount_vs_usual"],
        "simple rules": rules,
        "logistic regression": logistic_scores(train, valid),
        "XGBoost model": model.margin(valid.clues),
        "best possible": valid.is_fraud,
    }
    rows = {name: measure(score, valid.labels) for name, score in scores.items()}
    gain = recall_gain_range(scores["XGBoost model"], rules, valid.labels)
    return pd.DataFrame(rows).T, gain


def hide_each_scam(table: Table, model: ModelScorer, about: dict) -> pd.DataFrame:
    """Train without one scam type, then see how much of it is still caught."""
    train = table.days(FIRST_DAY, TRAIN_DAYS)
    valid = table.days(TRAIN_DAYS + 1, VALIDATION_DAYS)
    settings = {key: value for key, value in about.items() if key != "rounds"}
    seen = measure(model.margin(valid.clues), valid.labels)
    rules = measure(rule_score(valid.clues), valid.labels)
    rows = {}
    for scam in SCAM_TYPES:
        part = train.without(scam)
        blind = fit(part.clues, part.is_fraud, settings, about["rounds"])
        hidden = measure(blind.margin(valid.clues), valid.labels)
        rows[scam] = {
            "simple rules": rules[scam],
            "model, scam hidden": hidden[scam],
            "model, scam seen": seen[scam],
        }
    return pd.DataFrame(rows).T


def other_world(seed: int, folder: Path) -> tuple[int, dict, dict]:
    """Score different simulated people with the trained model, without retraining."""
    sim = simulate(SimConfig(seed=seed))
    table = make_table(sim.payments, sim.accounts, sim.labels)
    valid = table.days(TRAIN_DAYS + 1, VALIDATION_DAYS)
    model = ModelScorer.load(folder)
    return (
        seed,
        measure(model.margin(valid.clues), valid.labels),
        measure(rule_score(valid.clues), valid.labels),
    )


def read_data(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    payments = pd.read_csv(folder / "payments.csv", parse_dates=["paid_at"])
    accounts = pd.read_csv(folder / "accounts.csv", parse_dates=["opened_on"])
    return payments, accounts, pd.read_csv(folder / "labels.csv")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Train the fraud model")
    parser.add_argument("--data", type=Path, default=Path("data/simulated"))
    parser.add_argument("--out", type=Path, default=MODEL_DIR)
    parser.add_argument(
        "--other-seeds", type=int, nargs="*", default=[8, 9], help="other worlds"
    )
    args = parser.parse_args(argv)
    if not (args.data / "payments.csv").exists():
        parser.error(f"No data in {args.data}. Run: python -m transactiq.simulator")

    table = make_table(*read_data(args.data))
    model, about = train_model(table)
    comparison, gain = compare(table, model)
    numbers = comparison.round(4).to_dict("index")
    model.save(args.out, {"settings": about, "validation": numbers})
    show = "{:.3f}".format

    print("UPI-style simulated data. Trained on days 15-60, measured on days 61-75.")
    print(f"Saved {model.name} in {args.out} with settings {about}\n")
    print(comparison.to_string(float_format=show))
    print(
        "\nExtra fraud caught by the model over simple rules: "
        f"{gain[0] * 100:.0f} percentage points "
        f"(95% range {gain[1] * 100:.0f} to {gain[2] * 100:.0f})"
    )
    # Other worlds are slow to simulate, so they run beside the hidden-scam test.
    seeds = args.other_seeds
    with ProcessPoolExecutor(max_workers=2) as pool:
        others = pool.map(other_world, seeds, [args.out] * len(seeds))
        hidden = hide_each_scam(table, model, about)
        others = list(others)

    print("\nShare caught when a scam type is hidden during training:")
    print(hidden.to_string(float_format=show))
    if others:
        print("\nSame model on other simulated people, never seen in training:")
        for seed, ours, rules in others:
            for name, result in (("model", ours), ("rules", rules)):
                print(
                    f"seed {seed}, {name}: recall {result['recall']:.3f}, "
                    f"PR-AUC {result['pr_auc']:.3f}"
                )


if __name__ == "__main__":
    main()
