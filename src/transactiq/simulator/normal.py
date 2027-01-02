"""Everyday payments: shopping, friends, rent and shops paying suppliers."""

import numpy as np

from transactiq.simulator.config import DAY, HOUR, MERCHANT_CATEGORIES, PAYMENT_LIMIT
from transactiq.simulator.payments import Payments, tidy_amount
from transactiq.simulator.people import N_CONTACTS, N_FAVOURITES, World

MERCHANT_SHARE = 0.64  # of payments by count
NEW_RECEIVER_SHARE = 0.15


def add_normal_payments(world: World, out: Payments) -> None:
    _add_everyday(world, out)
    _add_rent(world, out)
    _add_shop_spending(world, out)


def _times(world: World, usual_hour: np.ndarray) -> np.ndarray:
    """Busier after payday and at weekends, near each person's usual hour."""
    rng, n = world.rng, len(usual_hour)
    days = np.arange(world.config.n_days)
    weight = np.ones(len(days))
    weight[days % 7 >= 5] = 1.15
    weight[days % 30 < 5] *= 1.25
    day = rng.choice(days, size=n, p=weight / weight.sum())
    near_usual = rng.normal(usual_hour, 2.8)
    anywhere = rng.normal(15, 5, n)
    hour = np.where(rng.random(n) < 0.7, near_usual, anywhere) % 24
    return (day * DAY + hour * HOUR).astype(np.int64)


def _favourite_weights(n: int) -> np.ndarray:
    weights = 1 / np.arange(1, n + 1)
    return weights / weights.sum()


def _add_everyday(world: World, out: Payments) -> None:
    rng = world.rng
    counts = rng.poisson(world.daily_rate * world.config.n_days)
    sender = np.repeat(np.arange(world.n_people), counts)
    n = len(sender)

    to_merchant = rng.random(n) < MERCHANT_SHARE
    is_new = rng.random(n) < NEW_RECEIVER_SHARE

    slot = rng.choice(N_FAVOURITES, size=n, p=_favourite_weights(N_FAVOURITES))
    popular = world.popularity / world.popularity.sum()
    any_merchant = world.n_people + rng.choice(len(popular), size=n, p=popular)
    merchant = np.where(is_new, any_merchant, world.favourites[sender, slot])

    slot = rng.choice(N_CONTACTS, size=n, p=_favourite_weights(N_CONTACTS))
    any_person = rng.integers(world.n_people, size=n)
    person = np.where(is_new, any_person, world.contacts[sender, slot])
    receiver = np.where(to_merchant, merchant, person)

    typical = np.full(n, 650.0)
    spread = np.full(n, 1.5)
    category = world.category[np.where(to_merchant, receiver - world.n_people, 0)]
    for name, (_, usual, name_spread, _) in MERCHANT_CATEGORIES.items():
        rows = to_merchant & (category == name)
        typical[rows], spread[rows] = usual, name_spread
    amount = typical * world.spend_scale[sender] * rng.lognormal(0, spread)
    amount = np.minimum(tidy_amount(rng, amount, to_merchant), PAYMENT_LIMIT)
    at = _times(world, world.usual_hour[sender])
    out.add_many(at, sender, receiver, amount, "normal")


def _add_rent(world: World, out: Payments) -> None:
    rng = world.rng
    for tenant in np.flatnonzero(rng.random(world.n_people) < 0.3):
        landlord = world.pick_person(before=1, exclude={int(tenant)})
        rent = tidy_amount(rng, 8_000 * world.spend_scale[tenant])[0]
        for first_day in range(0, world.config.n_days, 30):
            at = world.own_time(tenant, first_day + int(rng.integers(7)))
            out.add(at, int(tenant), landlord, float(rent), "normal")


def _add_shop_spending(world: World, out: Payments) -> None:
    """Shops take money from many people and pay it out. That is not fraud."""
    rng = world.rng
    for shop in range(world.n_people, world.n_accounts):
        suppliers = [world.pick_merchant(1, list(MERCHANT_CATEGORIES)) for _ in "abc"]
        suppliers += [world.pick_person(before=1) for _ in "ab"]
        n = rng.poisson(0.3 * world.config.n_days)
        amount = tidy_amount(rng, 3_500 * rng.lognormal(0, 1.0, n))
        out.add_many(
            _times(world, np.full(n, 15.0)),
            np.full(n, shop),
            rng.choice(suppliers, size=n),
            np.minimum(amount, PAYMENT_LIMIT),
            "normal",
        )
