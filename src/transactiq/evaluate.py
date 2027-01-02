"""Measures a score the way the analyst feels it: what is in the day's top 100?"""

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from transactiq.rule_check import CHECKS_PER_DAY, chance_checked
from transactiq.simulator.config import SCAM_TYPES


def measure(score, labels: pd.DataFrame, k: int = CHECKS_PER_DAY) -> dict[str, float]:
    """`labels` has one row per payment, with day, is_fraud and scam_type."""
    score = np.asarray(score, dtype=float)
    fraud = labels["is_fraud"].to_numpy() == 1
    checked = chance_checked(score, labels["day"].to_numpy(), k)
    result = {
        "pr_auc": average_precision_score(fraud, score),
        "precision": checked[fraud].sum() / checked.sum(),
        "recall": checked[fraud].mean(),
    }
    for scam in SCAM_TYPES:
        rows = (labels["scam_type"] == scam).to_numpy()
        result[scam] = checked[rows].mean() if rows.any() else np.nan
    return result


def per_day(score, labels: pd.DataFrame, k: int = CHECKS_PER_DAY) -> pd.DataFrame:
    """Fraud and fraud caught on each day."""
    checked = chance_checked(np.asarray(score, float), labels["day"].to_numpy(), k)
    table = pd.DataFrame(
        {"day": labels["day"].to_numpy(), "fraud": labels["is_fraud"].to_numpy()}
    )
    table["caught"] = checked * table["fraud"]
    return table.groupby("day")[["fraud", "caught"]].sum()


def recall_gain_range(
    new, old, labels: pd.DataFrame, k: int = CHECKS_PER_DAY
) -> tuple[float, float, float]:
    """Extra recall of `new` over `old`, with a 95% range from resampling days."""
    days = per_day(new, labels, k).join(per_day(old, labels, k).add_suffix("_old"))
    gain = (days["caught"] - days["caught_old"]).to_numpy()
    fraud = days["fraud"].to_numpy()
    rng = np.random.default_rng(0)
    picks = rng.integers(len(days), size=(4_000, len(days)))
    picks = picks[fraud[picks].sum(axis=1) > 0]  # a share of no fraud means nothing
    resampled = gain[picks].sum(axis=1) / fraud[picks].sum(axis=1)
    low, high = np.quantile(resampled, [0.025, 0.975])
    return float(gain.sum() / fraud.sum()), float(low), float(high)
