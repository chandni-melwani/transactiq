"""The four scams. Each varies, so it overlaps with normal behaviour."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from transactiq.simulator.config import DAY, HOUR, MINUTE, NEW_PHONE_LIMIT
from transactiq.simulator.payments import Payments, one_amount
from transactiq.simulator.people import World


@dataclass
class Crooks:
    """Mules (people who lend scammers an account), and dishonest shops."""

    account: np.ndarray
    begin: np.ndarray
    end: np.ndarray
    shops: np.ndarray

    def pick_mule(self, world: World, at: int) -> int:
        active = self.account[(self.begin <= at) & (at < self.end)]
        if len(active) == 0:  # nobody is active: reuse any mule with an open account
            active = self.account[world.opened_at[self.account] < at]
        return int(world.rng.choice(active))

    def pick_shop(self, world: World, at: int) -> int:
        return int(world.rng.choice(self.shops[world.opened_at[self.shops] < at]))


def recruit_crooks(world: World) -> Crooks:
    """Mules are ordinary people with ordinary payments. Some accounts are new.

    Dishonest shops also have genuine customers.
    """
    rng = world.rng
    n = world.config.scaled(70)
    people = np.arange(world.n_people)
    is_new = world.opened_at[people] > 0
    n_new = min(round(n * 0.3), int(is_new.sum()))
    new = rng.choice(people[is_new], size=n_new, replace=False)
    old = rng.choice(people[~is_new], size=n - n_new, replace=False)
    account = np.concatenate([old, new])
    begin = np.maximum(
        rng.uniform(-10 * DAY, world.end, n),
        world.opened_at[account] + rng.uniform(0, 5 * DAY, n),
    )
    shops = np.concatenate([world.merchants_in(c) for c in ("shopping", "travel")])
    shops = shops[np.argsort(-world.opened_at[shops])]  # newest first
    n_shops = min(world.config.scaled(6), 1 + len(shops) // 2)
    oldest = shops[-1:]  # always open, so there is always a shop to pick
    newer = rng.choice(shops[: len(shops) // 2], size=n_shops - 1, replace=False)
    return Crooks(
        account=account,
        begin=begin,
        end=begin + rng.uniform(4, 25, n) * DAY,
        shops=np.concatenate([oldest, newer]),
    )


def add_scams_on_victims(world: World, crooks: Crooks, out: Payments) -> None:
    makers = [(_account_takeover, 120), (_tricked_victim, 190), (_testing, 85)]
    for make, count in makers:
        for _ in range(world.config.scaled(count)):
            make(world, crooks, out)


def _victim(world: World, crooks: Crooks) -> tuple[int, int]:
    """A person who is not a mule, and a time near their usual hours."""
    day = world.any_day()
    mule_accounts = {int(account) for account in crooks.account}
    victim = world.pick_person(max(day - 3, 0) * DAY + 1, mule_accounts)
    return victim, world.own_time(victim, day)


def _scammer_time(world: World, usual: int) -> int:
    """A third of takeovers happen at night. The rest blend in."""
    if world.rng.random() < 0.33:
        return int(usual // DAY * DAY + world.rng.uniform(0, 6) * HOUR)
    return usual


def _account_takeover(world: World, crooks: Crooks, out: Payments) -> None:
    rng = world.rng
    victim, usual = _victim(world, crooks)
    begin = at = _scammer_time(world, usual)
    if rng.random() < 0.55:  # the scammer controls the victim's own phone
        for _ in range(rng.choice([1, 2, 3], p=[0.5, 0.3, 0.2])):
            amount = one_amount(rng, 5_000, 1.1, 100)
            receiver = _takeover_receiver(world, crooks, at)
            out.add(at, victim, receiver, amount, "remote_control", "account_takeover")
            at += world.gap(20 * MINUTE)
        return

    device = world.new_device()
    world.registrations.append((victim, begin))
    if rng.random() < 0.5:  # stay under the 24-hour limit
        left = NEW_PHONE_LIMIT
        for _ in range(rng.integers(1, 5)):
            at += world.gap(15 * MINUTE)
            amount = one_amount(rng, 1_400, 0.7, 100, NEW_PHONE_LIMIT)
            if amount > left or at > begin + DAY:
                break
            left -= amount
            receiver = _takeover_receiver(world, crooks, at)
            out.add(
                at, victim, receiver, amount, "new_phone", "account_takeover", device
            )
    else:  # wait until the limit ends
        at = begin + DAY + world.gap(3 * HOUR)
        for _ in range(rng.integers(1, 4)):
            amount = one_amount(rng, 7_000, 1.0, 200)
            receiver = _takeover_receiver(world, crooks, at)
            out.add(
                at, victim, receiver, amount, "new_phone", "account_takeover", device
            )
            at += world.gap(30 * MINUTE)
    _owner_gets_account_back(world, victim, begin, at)


def _owner_gets_account_back(world: World, victim: int, begin: int, last: int) -> None:
    """The owner is logged out meanwhile, then registers their own phone again."""
    recovered = last + world.gap(6 * HOUR)
    world.lockouts.append((victim, begin, recovered))
    world.registrations.append((victim, recovered))


def _takeover_receiver(world: World, crooks: Crooks, at: int) -> int:
    if world.rng.random() < 0.2:  # goods that are easy to resell
        return world.pick_merchant(at, ["shopping", "travel"])
    return crooks.pick_mule(world, at)


def _tricked_victim(world: World, crooks: Crooks, out: Payments) -> None:
    """The victim pays from their own phone, often at a normal hour."""
    rng = world.rng
    victim, at = _victim(world, crooks)
    fake_shop = rng.random() < 0.3
    story = "fake_shop" if fake_shop else "persuaded_to_pay"
    if fake_shop:
        receiver = crooks.pick_shop(world, at)
    else:
        receiver = crooks.pick_mule(world, at)
    for _ in range(rng.choice([1, 2, 3], p=[0.65, 0.22, 0.13])):
        amount = one_amount(rng, 1_800 if fake_shop else 4_000, 1.2, 50)
        out.add(at, victim, receiver, amount, story, "tricked_victim")
        at += world.gap(4 * HOUR, 1.5)


def _testing(world: World, crooks: Crooks, out: Payments) -> None:
    rng = world.rng
    victim, usual = _victim(world, crooks)
    begin = at = _scammer_time(world, usual)
    device, story = -1, "own_phone"
    new_phone = rng.random() < 0.25
    if new_phone:
        device, story = world.new_device(), "new_phone"
        world.registrations.append((victim, begin))
        at += 60

    receiver = crooks.pick_mule(world, at)
    tiny = float(rng.choice([1, 1, 2, 5, 10, rng.integers(11, 50)]))
    out.add(at, victim, receiver, tiny, story, "testing", device)
    at += world.gap(40 * MINUTE, 1.6)
    if new_phone and rng.random() < 0.5:
        at = max(at, begin + DAY + world.gap(2 * HOUR))
    if rng.random() < 0.4:
        receiver = crooks.pick_mule(world, at)
    high = NEW_PHONE_LIMIT - 50 if new_phone and at < begin + DAY else 100_000
    amount = one_amount(rng, 5_000, 1.0, 100, high)
    out.add(at, victim, receiver, amount, story, "testing", device)
    if new_phone:
        _owner_gets_account_back(world, victim, begin, at + 1)


def add_mule_payments(
    world: World, crooks: Crooks, scams: pd.DataFrame, out: Payments
) -> None:
    """Mules pass on about half of the scam money. The rest leaves as cash."""
    rng = world.rng
    received = scams[
        scams["receiver"].isin(crooks.account)
        & (scams["amount"] >= 200)
        & (scams["scam_type"] != "none")
    ]
    for row in received.itertuples():
        if rng.random() < 0.45:
            continue
        mule, at = int(row.receiver), int(row.at)
        parts = int(rng.choice([1, 2, 3], p=[0.55, 0.3, 0.15]))
        for _ in range(parts):
            at += world.gap(3 * HOUR, 1.6)
            draw = rng.random()
            if draw < 0.35:
                receiver = crooks.pick_mule(world, at)
            elif draw < 0.6:
                receiver = world.pick_contact(mule, at)
            elif draw < 0.8:
                receiver = world.pick_person(at, {mule})
            else:
                receiver = world.pick_merchant(at, ["shopping", "travel"])
            share = row.amount * rng.uniform(0.7, 1) / parts
            amount = one_amount(rng, share, 0.05, 20)
            out.add(at, mule, receiver, amount, "passed_on", "mule_account")
