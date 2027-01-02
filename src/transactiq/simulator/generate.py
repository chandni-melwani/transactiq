"""Puts everything together and saves it."""

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from transactiq.simulator.config import SimConfig
from transactiq.simulator.lookalikes import add_lookalikes
from transactiq.simulator.normal import add_normal_payments
from transactiq.simulator.payments import Payments, enforce_rules
from transactiq.simulator.people import World, build_world
from transactiq.simulator.scams import (
    add_mule_payments,
    add_scams_on_victims,
    recruit_crooks,
)

TIMEZONE = "Asia/Kolkata"


@dataclass
class Simulation:
    payments: pd.DataFrame  # what is known when a payment is made
    accounts: pd.DataFrame
    labels: pd.DataFrame  # the answers: never use these to make clues
    registrations: pd.DataFrame  # for tests only, not saved


def simulate(config: SimConfig | None = None) -> Simulation:
    config = config or SimConfig()
    rng = np.random.default_rng(config.seed)
    world = build_world(config, rng)
    crooks = recruit_crooks(world)

    out = Payments()
    add_lookalikes(world, out)
    add_scams_on_victims(world, crooks, out)
    add_normal_payments(world, out)

    # Mules can only pass on money from payments that really went through.
    went_through = enforce_rules(world, out.frame())
    add_mule_payments(world, crooks, went_through, out)
    return _finish(world, enforce_rules(world, out.frame()))


def _shuffled_ids(rng: np.random.Generator, prefix: str, n: int) -> np.ndarray:
    """Random, unique IDs, so neither value nor order says anything."""
    numbers = rng.choice(np.arange(10_000_000, 100_000_000), size=n, replace=False)
    return np.array([f"{prefix}{number}" for number in numbers], dtype=object)


def _finish(world: World, df: pd.DataFrame) -> Simulation:
    rng = world.rng
    # Shuffle first: payments in the same second then have no telling order.
    df = df.iloc[rng.permutation(len(df))].sort_values("at", kind="stable")
    df = df.reset_index(drop=True)

    account_ids = _shuffled_ids(rng, "A", world.n_accounts)
    device_ids = _shuffled_ids(rng, "D", world.n_devices)
    payment_ids = _shuffled_ids(rng, "P", len(df))
    start = pd.Timestamp(world.config.start, tz=TIMEZONE)

    payments = pd.DataFrame(
        {
            "payment_id": payment_ids,
            "paid_at": start + pd.to_timedelta(df["at"], unit="s"),
            "sender_id": account_ids[df["sender"]],
            "receiver_id": account_ids[df["receiver"]],
            "amount": df["amount"].round(2),
            "device_id": device_ids[df["device"]],
        }
    )
    labels = pd.DataFrame(
        {
            "payment_id": payment_ids,
            "is_fraud": (df["scam_type"] != "none").astype("int8"),
            "scam_type": df["scam_type"],
            "story": df["story"],
        }
    )
    opened = start + pd.to_timedelta(world.opened_at, unit="s")
    accounts = pd.DataFrame(
        {
            "account_id": account_ids,
            "kind": np.repeat(
                ["person", "merchant"], [world.n_people, len(world.category)]
            ),
            "category": np.concatenate(
                [np.full(world.n_people, "person"), world.category]
            ),
            "opened_on": opened.tz_localize(None).normalize(),
        }
    )
    registrations = pd.DataFrame(
        [
            (account_ids[account], start + pd.Timedelta(seconds=at))
            for account, at in world.registrations
        ],
        columns=["account_id", "registered_at"],
    )
    accounts = accounts.sort_values("account_id").reset_index(drop=True)
    return Simulation(payments, accounts, labels, registrations)


def main(argv: list[str] | None = None) -> None:
    default = SimConfig()
    parser = argparse.ArgumentParser(description="Make UPI-style simulated data")
    parser.add_argument("--seed", type=int, default=default.seed)
    parser.add_argument("--people", type=int, default=default.n_people)
    parser.add_argument("--merchants", type=int, default=default.n_merchants)
    parser.add_argument("--days", type=int, default=default.n_days)
    parser.add_argument("--out", type=Path, default=Path("data/simulated"))
    args = parser.parse_args(argv)

    result = simulate(
        SimConfig(
            seed=args.seed,
            n_people=args.people,
            n_merchants=args.merchants,
            n_days=args.days,
        )
    )
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("payments", "accounts", "labels"):
        getattr(result, name).to_csv(args.out / f"{name}.csv", index=False)

    fraud = result.labels["is_fraud"]
    print(f"UPI-style simulated data saved to {args.out}")
    print(f"{len(fraud):,} payments, {fraud.sum():,} fraud ({fraud.mean():.2%})")
    print(result.labels["story"].value_counts().to_string())
