"""A simple points score, the standard starting point before a model.

Each rule that fires adds its points. The points are judgement, not learned.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Rule:
    name: str
    clue: str  # the main clue behind it, used to explain the score
    points: int
    fires: Callable[[pd.DataFrame], pd.Series]


RULES = [
    Rule("above_usual", "amount_vs_usual", 15, lambda c: c["amount_vs_usual"] >= 3),
    Rule("far_above_usual", "amount_vs_usual", 10, lambda c: c["amount_vs_usual"] >= 8),
    Rule(
        "new_receiver",
        "times_paid_receiver",
        10,
        lambda c: c["times_paid_receiver"] == 0,
    ),
    Rule("new_phone", "phone_age_days", 20, lambda c: c["phone_age_days"] <= 7),
    Rule(
        "unusual_hour",
        "usual_hour_share",
        10,
        lambda c: (c["usual_hour_share"] < 0.05) & (c["sender_history"] >= 20),
    ),
    Rule("many_payments", "sent_last_hour", 10, lambda c: c["sent_last_hour"] >= 2),
    Rule("new_account", "receiver_age_days", 15, lambda c: c["receiver_age_days"] < 30),
    Rule(
        "sender_jump",
        "receiver_sender_jump",
        10,
        lambda c: (c["receiver_new_senders"] >= 2) & (c["receiver_sender_jump"] >= 0.1),
    ),
    Rule(
        "tiny_then_large",
        "days_since_tiny",
        20,
        lambda c: (c["days_since_tiny"] <= 1) & (c["amount"] >= 500),
    ),
    Rule(
        "passing_money_on",
        "share_sent_on",
        20,
        lambda c: (c["received_last_day"] >= 1_000) & (c["share_sent_on"] >= 0.3),
    ),
    Rule(
        "receiver_empties",
        "receiver_share_sent_on",
        10,
        lambda c: (
            (c["receiver_share_sent_on"] >= 0.6) & (c["receiver_is_merchant"] == 0)
        ),
    ),
]


def rule_points(clues: pd.DataFrame) -> pd.DataFrame:
    """Points from each rule, one column per rule."""
    return pd.DataFrame(
        {rule.name: rule.fires(clues) * rule.points for rule in RULES},
        index=clues.index,
    )


def rule_score(clues: pd.DataFrame) -> pd.Series:
    """0 to 100. A fraction of a point breaks ties by how unusual the amount is."""
    points = rule_points(clues).sum(axis=1)
    tie_break = np.minimum(np.log1p(clues["amount_vs_usual"]) / 10, 0.9)
    return np.minimum(points + tie_break, 100.0).rename("score")
