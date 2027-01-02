"""What turns clues into a score: the trained model, or the simple rules."""

import logging
from pathlib import Path
from typing import Protocol

import pandas as pd

from transactiq.clues import CLUES
from transactiq.model import MODEL_DIR, ModelScorer
from transactiq.rules import RULES, rule_points, rule_score

log = logging.getLogger(__name__)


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


def get_scorer(folder: Path = MODEL_DIR) -> Scorer:
    """The trained model if there is one, otherwise the rules.

    A model that exists but cannot be used is an error, not a quiet switch to rules.
    """
    if (folder / "about.json").exists():
        return ModelScorer.load(folder)
    log.warning("No trained model in %s, so the simple rules are used", folder)
    return RuleScorer()
