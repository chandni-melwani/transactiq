"""Time-based train, validation and test split."""

import pandas as pd

TRAIN_LAST_DAY = 15
VALIDATION_LAST_DAY = 20


def split_by_day(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split into train, validation and test, oldest first."""
    day = (df["step"] - 1) // 24 + 1  # one step is one hour
    train = df[day <= TRAIN_LAST_DAY]
    validation = df[(day > TRAIN_LAST_DAY) & (day <= VALIDATION_LAST_DAY)]
    test = df[day > VALIDATION_LAST_DAY]
    return train, validation, test
