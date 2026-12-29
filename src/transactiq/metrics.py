"""Ranking metrics for a limited daily review capacity."""

import numpy as np
import pandas as pd


def precision_recall_at_k(day, is_fraud, score, k: int) -> tuple[float, float]:
    """Mean daily precision and recall when the top k scores are reviewed."""
    df = pd.DataFrame(
        {
            "day": np.asarray(day),
            "fraud": np.asarray(is_fraud),
            "score": np.asarray(score),
        }
    )
    top = df.sort_values("score", ascending=False, kind="stable").groupby("day").head(k)
    hits = top.groupby("day")["fraud"].sum()
    precision = hits / top.groupby("day").size()
    recall = hits / df.groupby("day")["fraud"].sum()
    return float(precision.mean()), float(recall.mean())
