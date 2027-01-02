"""The fraud model: XGBoost, which adds up many small decision trees."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

from transactiq.clues import CLUES

MODEL_DIR = Path("models")
# Shown risk for a payment riskier than this share of training payments. The analyst
# checks about 1 payment in 40 (the top 2.5%), which is where the risk reaches 50.
RISK_SCALE = {0.0: 0, 0.5: 5, 0.9: 25, 0.975: 50, 0.99: 65, 0.999: 90, 1.0: 100}


class ModelScorer:
    """Scores with a trained model. Same shape as `RuleScorer`."""

    def __init__(self, booster: xgb.Booster, scale: list[tuple[float, float]]) -> None:
        self._booster = booster
        self._scale = scale
        raw = bytes(booster.save_raw("json"))
        self.name = f"model-{hashlib.sha256(raw).hexdigest()[:8]}"

    def margin(self, clues: pd.DataFrame) -> np.ndarray:
        """The model's own output. Higher is riskier."""
        return self._booster.predict(xgb.DMatrix(clues[CLUES]), output_margin=True)

    def score(self, clues: pd.DataFrame) -> pd.Series:
        """Risk from 0 to 100: a ranking, not a probability of fraud."""
        points, risks = zip(*self._scale, strict=True)
        risk = np.interp(self.margin(clues), points, risks)
        return pd.Series(risk, index=clues.index, name="score")

    def parts(self, clues: pd.DataFrame) -> pd.DataFrame:
        """SHAP values: how much each clue moved each score, up or down."""
        values = self._booster.predict(xgb.DMatrix(clues[CLUES]), pred_contribs=True)
        return pd.DataFrame(values[:, :-1], index=clues.index, columns=CLUES)

    def save(self, folder: Path, about: dict) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self._booster.save_model(folder / "model.json")
        details = {"name": self.name, "clues": CLUES, "scale": self._scale} | about
        text = json.dumps(details, indent=2)
        (folder / "about.json").write_text(text, encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "ModelScorer":
        about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
        if about["clues"] != CLUES:
            raise ValueError("The model was trained on other clues. Train it again.")
        booster = xgb.Booster()
        booster.load_model(folder / "model.json")
        return cls(booster, [tuple(point) for point in about["scale"]])


def fit(
    clues: pd.DataFrame, is_fraud: np.ndarray, settings: dict, rounds: int
) -> ModelScorer:
    """Train on these payments and set the 0-100 scale from them."""
    data = xgb.DMatrix(clues[CLUES], label=is_fraud)
    booster = xgb.train(BASE_SETTINGS | settings, data, rounds)
    margin = booster.predict(data, output_margin=True)
    points = np.quantile(margin, list(RISK_SCALE)).astype(float)
    # Leave room at the top, so riskier payments than any seen in training still rank.
    points[-1] += 1.0
    points = np.maximum.accumulate(points + np.arange(len(points)) * 1e-9)
    scale = list(zip(points.tolist(), map(float, RISK_SCALE.values()), strict=True))
    return ModelScorer(booster, scale)


BASE_SETTINGS = {
    "objective": "binary:logistic",
    "eval_metric": "aucpr",
    "tree_method": "hist",
    "eta": 0.05,
    "subsample": 0.8,
    "colsample_bytree": 0.7,
    "lambda": 5.0,
    "seed": 0,
    "nthread": 4,
}
CHOICES = [
    {"max_depth": depth, "min_child_weight": weight}
    for depth in (3, 5)
    for weight in (2, 10)
]


def choose_settings(
    clues: pd.DataFrame, is_fraud: np.ndarray, earlier: np.ndarray
) -> tuple[dict, int]:
    """Pick settings by training on the earlier days and testing on the later ones.

    Both are training days, so the validation days play no part in the choice.
    """
    first = xgb.DMatrix(clues.loc[earlier, CLUES], label=is_fraud[earlier])
    second = xgb.DMatrix(clues.loc[~earlier, CLUES], label=is_fraud[~earlier])
    best = (-1.0, {}, 0)
    for settings in CHOICES:
        booster = xgb.train(
            BASE_SETTINGS | settings,
            first,
            600,
            evals=[(second, "later_days")],
            early_stopping_rounds=40,
            verbose_eval=False,
        )
        if booster.best_score > best[0]:
            best = (booster.best_score, settings, booster.best_iteration + 1)
    return best[1], best[2]
