"""A growing list of payments, and the rules every payment must follow."""

import numpy as np
import pandas as pd

from transactiq.simulator.config import (
    DAY,
    HIGH_LIMIT,
    HIGH_LIMIT_CATEGORIES,
    NEW_PHONE_LIMIT,
    PAYMENT_LIMIT,
)
from transactiq.simulator.people import World

OWNER_PHONE = -1  # replaced later by the phone the sender owned at that time


class Payments:
    def __init__(self) -> None:
        self._parts: list[pd.DataFrame] = []
        self._rows: list[tuple] = []

    def add(
        self, at, sender, receiver, amount, story, scam_type="none", device=OWNER_PHONE
    ) -> None:
        """Add one payment."""
        self._rows.append((at, sender, receiver, amount, device, scam_type, story))

    def add_many(self, at, sender, receiver, amount, story) -> None:
        """Add arrays of innocent payments."""
        part = pd.DataFrame(
            {"at": at, "sender": sender, "receiver": receiver, "amount": amount}
        )
        self._parts.append(
            part.assign(device=OWNER_PHONE, scam_type="none", story=story)
        )

    def frame(self) -> pd.DataFrame:
        columns = [
            "at",
            "sender",
            "receiver",
            "amount",
            "device",
            "scam_type",
            "story",
        ]
        rows = pd.DataFrame(self._rows, columns=columns)
        return pd.concat([*self._parts, rows], ignore_index=True)[columns]


def tidy_amount(rng: np.random.Generator, amount, to_merchant=False):
    """Round the way people do. Scams use this too, so rounding is no clue."""
    amount = np.atleast_1d(np.asarray(amount, dtype=float))
    step = np.select(
        [amount < 200, amount < 2_000, amount < 20_000], [10, 50, 100], 500
    )
    round_numbers = np.maximum(np.round(amount / step) * step, 1)
    draw = rng.random(len(amount))
    exact = np.where(draw < 0.9, np.round(amount), np.round(amount, 2))
    keeps_exact = rng.random(len(amount)) < np.where(to_merchant, 0.7, 0.25)
    return np.maximum(np.where(keeps_exact, exact, round_numbers), 1)


def one_amount(rng, typical: float, spread: float, low=1, high=PAYMENT_LIMIT) -> float:
    """One tidy amount. Half of all draws fall below `typical`."""
    amount = float(np.clip(rng.lognormal(np.log(typical), spread), low, high))
    return float(min(tidy_amount(rng, amount)[0], high))


def enforce_rules(world: World, df: pd.DataFrame) -> pd.DataFrame:
    """Drop payments that could not have happened. Think of them as declined."""
    sender, receiver = df["sender"].to_numpy(), df["receiver"].to_numpy()
    at = df["at"].to_numpy()

    limit = np.full(world.n_accounts, PAYMENT_LIMIT)
    limit[world.n_people :][np.isin(world.category, HIGH_LIMIT_CATEGORIES)] = HIGH_LIMIT
    keep = (
        (at >= 0)
        & (at < world.end)
        & (at >= world.opened_at[sender])
        & (at >= world.opened_at[receiver])
        & (sender != receiver)
        & (df["amount"].to_numpy() <= limit[receiver])
    )
    df = df[keep].sort_values("at", kind="stable").reset_index(drop=True)
    df = _drop_locked_out(world, df)
    df = _use_owner_phones(world, df)
    return _apply_new_phone_limit(world, df)


def _rows_by_sender(df: pd.DataFrame) -> dict[int, np.ndarray]:
    return df.groupby("sender").indices


def _drop_locked_out(world: World, df: pd.DataFrame) -> pd.DataFrame:
    rows_of = _rows_by_sender(df)
    at = df["at"].to_numpy()
    innocent = (df["scam_type"] == "none").to_numpy()
    keep = np.ones(len(df), dtype=bool)
    for account, begin, end in world.lockouts:
        rows = rows_of.get(account, np.array([], dtype=int))
        locked = (at[rows] >= begin) & (at[rows] < end) & innocent[rows]
        keep[rows[locked]] = False
    return df[keep].reset_index(drop=True)


def _use_owner_phones(world: World, df: pd.DataFrame) -> pd.DataFrame:
    device = df["device"].to_numpy().copy()
    unset = device == OWNER_PHONE
    device[unset] = df["sender"].to_numpy()[unset]  # the starting device
    at = df["at"].to_numpy()
    rows_of = _rows_by_sender(df)
    for account, changes in world.phone_changes.items():
        rows = rows_of.get(account, np.array([], dtype=int))
        rows = rows[unset[rows]]
        for changed_at, new_device in sorted(changes):
            device[rows[at[rows] >= changed_at]] = new_device
    return df.assign(device=device)


def _apply_new_phone_limit(world: World, df: pd.DataFrame) -> pd.DataFrame:
    rows_of = _rows_by_sender(df)
    at, amount = df["at"].to_numpy(), df["amount"].to_numpy()
    keep = np.ones(len(df), dtype=bool)
    for account, begin in sorted(world.registrations):
        rows = rows_of.get(account, np.array([], dtype=int))
        spent = 0.0
        for row in rows[(at[rows] >= begin) & (at[rows] < begin + DAY)]:
            if not keep[row]:
                continue
            if spent + amount[row] > NEW_PHONE_LIMIT:
                keep[row] = False
            else:
                spent += amount[row]
    return df[keep].reset_index(drop=True)
