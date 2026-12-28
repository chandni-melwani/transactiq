"""Fraud model features, shared by notebooks, tests and the API."""

import pandas as pd

SCORED_TYPES = ["TRANSFER", "CASH_OUT"]

BASE_FEATURES = [
    "amount",
    "is_transfer",
    "hour",
    "dest_prior_count",
    "dest_prior_amount",
    "is_new_dest",
]
BALANCE_FEATURES = [
    "oldbalanceOrg",
    "oldbalanceDest",
    "sender_zero_balance",
    "drains_sender",
]


def build_features(transactions: pd.DataFrame) -> pd.DataFrame:
    """Return the scored transactions with feature columns added.

    Other transaction types are dropped. Receiver history counts only
    earlier steps, so rows in the same step never see each other.
    """
    df = transactions[transactions["type"].isin(SCORED_TYPES)]
    df = df.reset_index(drop=True)

    per_step = df.groupby(["nameDest", "step"])["amount"].agg(["size", "sum"])
    prior = per_step.groupby(level="nameDest").cumsum() - per_step
    prior.columns = ["dest_prior_count", "dest_prior_amount"]
    df = df.join(prior, on=["nameDest", "step"])

    df["is_new_dest"] = (df["dest_prior_count"] == 0).astype("int8")
    df["hour"] = df["step"] % 24
    df["is_transfer"] = (df["type"] == "TRANSFER").astype("int8")
    df["sender_zero_balance"] = (df["oldbalanceOrg"] == 0).astype("int8")
    df["drains_sender"] = (
        (df["oldbalanceOrg"] > 0) & (df["amount"] >= df["oldbalanceOrg"])
    ).astype("int8")
    return df
