"""Time-based train, validation and test split."""

import pandas as pd

# Our simulated data, in days from its start.
FIRST_DAY = 15  # earlier days have too little history to compare with
TRAIN_DAYS = 60
VALIDATION_DAYS = 75  # later days are the final test

# PaySim, used by the notebooks.
TRAIN_LAST_DAY = 15
VALIDATION_LAST_DAY = 20


def day_number(paid_at: pd.Series) -> pd.Series:
    """1 for the first day of the data, counted from midnight in India."""
    local = paid_at.dt.tz_convert("Asia/Kolkata")
    return (local.dt.normalize() - local.min().normalize()).dt.days + 1


def split_by_day(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split PaySim into train, validation and test, oldest first."""
    day = (df["step"] - 1) // 24 + 1  # one step is one hour
    train = df[day <= TRAIN_LAST_DAY]
    validation = df[(day > TRAIN_LAST_DAY) & (day <= VALIDATION_LAST_DAY)]
    test = df[day > VALIDATION_LAST_DAY]
    return train, validation, test
