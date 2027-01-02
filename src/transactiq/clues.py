"""Clues: each payment compared with the past of the people involved.

Training and the live app both use `build_clues`, so they cannot drift apart.
Every clue uses only payments made before the one being judged.
"""

import numpy as np
import pandas as pd

HOUR = 3_600
DAY = 24 * HOUR
NEVER = 10_000.0  # days; stands for "has not happened"
TINY = 50  # rupees

CLUES = [
    "amount",
    "amount_vs_usual",
    "amount_vs_largest",
    "amount_vs_previous",
    "times_paid_receiver",
    "usual_hour_share",
    "sender_history",
    "sent_last_hour",
    "sent_last_day",
    "phone_age_days",
    "days_since_tiny",
    "days_since_tiny_to_receiver",
    "received_last_day",
    "share_sent_on",
    "sender_age_days",
    "receiver_age_days",
    "receiver_is_merchant",
    "receiver_new_senders",
    "receiver_sender_jump",
    "receiver_received",
    "receiver_share_sent_on",
]


class _Events:
    """Counts or sums of past events for an account, within a time window."""

    def __init__(self, account: np.ndarray, at: np.ndarray, amount=None) -> None:
        order = np.lexsort((at, account))
        self._span = int(at.max()) + 1 if len(at) else 1
        self._key = (account * self._span + at)[order]
        value = np.ones(len(at)) if amount is None else amount
        self._total = np.concatenate([[0.0], np.cumsum(value[order])])

    def before(self, account, at, window: int | None = None) -> np.ndarray:
        """Total for events strictly before `at`, and no older than `window`."""
        begin = np.zeros_like(at) if window is None else np.maximum(at - window, 0)
        # Keep both ends inside this account's range. The start is worked out first:
        # shortening `at` before that would move the window to an earlier time.
        begin, at = np.minimum(begin, self._span), np.minimum(at, self._span)
        first = np.searchsorted(self._key, account * self._span + begin)
        last = np.searchsorted(self._key, account * self._span + at)
        # Rounding hides tiny float differences between short and long histories.
        return np.round(self._total[last] - self._total[first], 2)


def build_clues(payments: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    """One row per payment, in the input's order and with its index."""
    df = payments[
        ["payment_id", "paid_at", "sender_id", "receiver_id", "amount", "device_id"]
    ].sort_values(["paid_at", "payment_id"])
    local = df["paid_at"].dt.tz_convert("Asia/Kolkata")
    epoch = pd.Timestamp(0, tz="UTC")
    at = ((df["paid_at"] - epoch) // pd.Timedelta(seconds=1)).to_numpy(dtype="int64")
    at = at - at.min() + 1 if len(at) else at
    amount = df["amount"].to_numpy(dtype=float)
    hour = local.dt.hour.to_numpy()

    code = pd.Series(range(len(accounts)), index=accounts["account_id"].to_numpy())
    sender = df["sender_id"].map(code).to_numpy(dtype="int64")
    receiver = df["receiver_id"].map(code).to_numpy(dtype="int64")
    opened = accounts["opened_on"].to_numpy(dtype="datetime64[D]")
    today = local.dt.tz_localize(None).to_numpy().astype("datetime64[D]")
    is_merchant = (accounts["kind"] == "merchant").to_numpy()

    clues: dict[str, np.ndarray] = {"amount": amount}

    # The payment against the sender's own past.
    by_sender = df.groupby("sender_id")["amount"]
    history = by_sender.cumcount().to_numpy()
    past_total = np.round(by_sender.cumsum().to_numpy() - amount, 2)
    usual = np.where(history > 0, past_total / np.maximum(history, 1), amount)
    largest = by_sender.cummax().groupby(df["sender_id"]).shift().to_numpy()
    previous = by_sender.shift().to_numpy()
    clues["amount_vs_usual"] = amount / usual
    clues["amount_vs_largest"] = np.where(history > 0, amount / largest, 1.0)
    clues["amount_vs_previous"] = np.where(history > 0, amount / previous, 1.0)
    times_paid = df.groupby(["sender_id", "receiver_id"]).cumcount().to_numpy()
    clues["times_paid_receiver"] = times_paid
    clues["usual_hour_share"] = _hour_share(sender, hour)
    clues["sender_history"] = history
    sent = _Events(sender, at)
    clues["sent_last_hour"] = sent.before(sender, at, HOUR)
    clues["sent_last_day"] = sent.before(sender, at, DAY)
    clues["phone_age_days"] = _phone_age(df, at)

    # A tiny payment, then a larger one.
    tiny = amount < TINY
    pair = df["sender_id"] + ">" + df["receiver_id"]
    clues["days_since_tiny"] = _days_since(df["sender_id"], tiny, at)
    clues["days_since_tiny_to_receiver"] = _days_since(pair, tiny, at)

    # Money coming in and quickly going out.
    money_in = _Events(receiver, at, amount)
    money_out = _Events(sender, at, amount)
    got = money_in.before(sender, at, DAY)
    clues["received_last_day"] = got
    clues["share_sent_on"] = _share(amount, got)
    clues["sender_age_days"] = (today - opened[sender]).astype(float)

    # The receiver.
    clues["receiver_age_days"] = (today - opened[receiver]).astype(float)
    clues["receiver_is_merchant"] = is_merchant[receiver]
    first_time = times_paid == 0
    new_senders = _Events(receiver[first_time], at[first_time])
    recent = new_senders.before(receiver, at, DAY)
    clues["receiver_new_senders"] = recent
    clues["receiver_sender_jump"] = recent / (1 + new_senders.before(receiver, at))
    receiver_got = money_in.before(receiver, at, 3 * DAY)
    clues["receiver_received"] = receiver_got
    clues["receiver_share_sent_on"] = _share(
        money_out.before(receiver, at, 3 * DAY), receiver_got
    )
    table = pd.DataFrame(clues, index=df.index)[CLUES].astype(float)
    return table.loc[payments.index]


def _share(part: np.ndarray, whole: np.ndarray) -> np.ndarray:
    """Part of the whole, at most 1.5, and 0 when there is no whole."""
    return np.where(whole > 0, np.minimum(part / np.maximum(whole, 1), 1.5), 0.0)


def _phone_age(df: pd.DataFrame, at: np.ndarray) -> np.ndarray:
    """Days since a changed phone first appeared. A first phone is not "new"."""
    when = pd.Series(at, index=df.index)
    first_seen = when.groupby([df["sender_id"], df["device_id"]]).transform("min")
    first_phone = df.groupby("sender_id")["device_id"].transform("first")
    changed = (df["device_id"] != first_phone).to_numpy()
    return np.where(changed, (at - first_seen.to_numpy()) / DAY, NEVER)


def _days_since(group: pd.Series, event: np.ndarray, at: np.ndarray) -> np.ndarray:
    key = group.to_numpy()
    when = pd.Series(np.where(event, at, np.nan))
    last = when.groupby(key).ffill().groupby(key).shift().to_numpy()
    return np.where(np.isnan(last), NEVER, (at - last) / DAY)


def _hour_share(sender: np.ndarray, hour: np.ndarray) -> np.ndarray:
    """Share of the sender's earlier payments made within an hour of this one."""
    order = np.argsort(sender, kind="stable")
    ordered, hours = sender[order], hour[order]
    rows = np.arange(len(hour))
    one_hot = np.zeros((len(hour), 24), dtype=np.int32)
    one_hot[rows, hours] = 1
    before = np.cumsum(one_hot, axis=0, dtype=np.int32) - one_hot
    start = np.searchsorted(ordered, ordered)
    near = np.zeros(len(hour))
    for shift in (-1, 0, 1):
        column = (hours + shift) % 24
        near += before[rows, column] - before[start, column]
    history = rows - start
    share = np.empty(len(hour))
    share[order] = np.where(history > 0, near / np.maximum(history, 1), 1.0)
    return share
