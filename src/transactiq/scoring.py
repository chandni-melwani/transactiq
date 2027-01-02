"""What turns clues into a score. The model added later has the same shape."""

from typing import Protocol

import pandas as pd

from transactiq.clues import CLUES
from transactiq.rules import RULES, rule_points, rule_score


class Scorer(Protocol):
    name: str

    def score(self, clues: pd.DataFrame) -> pd.Series:
        """0 (calm) to 100 (risky) for each payment."""

    def parts(self, clues: pd.DataFrame) -> pd.DataFrame:
        """How much each clue moved each score. One column per clue."""


class RuleScorer:
    name = "rules-1"

    def score(self, clues: pd.DataFrame) -> pd.Series:
        return rule_score(clues)

    def parts(self, clues: pd.DataFrame) -> pd.DataFrame:
        points = rule_points(clues)
        parts = pd.DataFrame(0.0, index=clues.index, columns=CLUES)
        for rule in RULES:
            parts[rule.clue] += points[rule.name]
        return parts


def get_scorer() -> Scorer:
    return RuleScorer()
