"""Innocent payments that look suspicious."""

from transactiq.simulator.config import DAY, HIGH_LIMIT, HOUR, MINUTE
from transactiq.simulator.payments import Payments, one_amount
from transactiq.simulator.people import World


def add_lookalikes(world: World, out: Payments) -> None:
    """Counts are for the default size. They are assumptions, not statistics."""
    makers = [
        (_new_phone_hospital_bill, 170),
        (_rent_deposit, 200),
        (_id_check, 300),
        (_group_collection, 130),
        (_family_pass_on, 260),
        (_night_emergency, 200),
        (_shopping_burst, 130),
    ]
    for make, count in makers:
        for _ in range(world.config.scaled(count)):
            make(world, out)


def _someone(world: World) -> tuple[int, int]:
    """A person and a moment when their account is a few days old or more."""
    day = world.any_day()
    person = world.pick_person(before=(day - 3) * DAY)
    return person, world.own_time(person, day)


def _new_phone_hospital_bill(world: World, out: Payments) -> None:
    rng = world.rng
    person, at = _someone(world)
    changed = at - int(rng.uniform(1.0, 6) * DAY)
    if changed > max(0, world.opened_at[person]):
        world.change_phone(person, changed)
    hospital = world.pick_merchant(at, ["hospital"])
    for _ in range(rng.integers(1, 4)):
        amount = one_amount(rng, 12_000, 1.0, 500, HIGH_LIMIT)
        out.add(at, person, hospital, amount, "new_phone_hospital_bill")
        at += world.gap(5 * HOUR)


def _rent_deposit(world: World, out: Payments) -> None:
    rng = world.rng
    person, at = _someone(world)
    landlord = world.pick_person(at, {person})
    if rng.random() < 0.4:
        out.add(at, person, landlord, float(rng.choice([1, 1, 10])), "rent_deposit")
        at += world.gap(10 * MINUTE)
    out.add(at, person, landlord, one_amount(rng, 15_000, 0.8, 1_000), "rent_deposit")


def _id_check(world: World, out: Payments) -> None:
    rng = world.rng
    person, at = _someone(world)
    receiver = world.pick_person(at, {person})
    out.add(at, person, receiver, float(rng.choice([1, 1, 1, 2, 5, 10])), "id_check")
    at += world.gap(15 * MINUTE, 1.6)
    out.add(at, person, receiver, one_amount(rng, 4_000, 1.1, 50), "id_check")


def _group_collection(world: World, out: Payments) -> None:
    """Friends or a club pay one person, who then pays the hotel or caterer."""
    rng = world.rng
    organiser, at = _someone(world)
    share = one_amount(rng, 900, 0.8, 50, 8_000)
    total = 0.0
    last = at
    for _ in range(rng.integers(4, 15)):
        friend = world.pick_person(at, {organiser})
        paid = at + int(rng.exponential(1.0 * DAY))
        out.add(paid, friend, organiser, share, "group_collection")
        total += share
        last = max(last, paid)
    at = last + world.gap(3 * HOUR, 1.5)
    if rng.random() < 0.6:
        payee = world.pick_merchant(at, ["travel", "food", "shopping"])
    else:
        payee = world.pick_person(at, {organiser})
    parts = int(rng.integers(1, 4))
    for _ in range(parts):
        amount = one_amount(rng, total * rng.uniform(0.8, 1) / parts, 0.05, 50)
        out.add(at, organiser, payee, amount, "group_collection")
        at += world.gap(2 * HOUR)


def _family_pass_on(world: World, out: Payments) -> None:
    """Money comes from family and is quickly sent on, such as for fees."""
    rng = world.rng
    person, at = _someone(world)
    relative = world.pick_contact(person, at)
    amount = one_amount(rng, 6_000, 1.0, 300)
    out.add(at, relative, person, amount, "family_pass_on")
    parts = int(rng.choice([1, 1, 2, 3]))
    for _ in range(parts):
        at += world.gap(2 * HOUR, 1.5)
        draw = rng.random()
        if draw < 0.4:
            payee = world.pick_merchant(at, ["education", "hospital", "shopping"])
        elif draw < 0.7:
            payee = world.pick_contact(person, at)
        else:
            payee = world.pick_person(at, {person})
        part = one_amount(rng, amount * rng.uniform(0.7, 1) / parts, 0.05, 20)
        out.add(at, person, payee, part, "family_pass_on")


def _night_emergency(world: World, out: Payments) -> None:
    rng = world.rng
    person, _ = _someone(world)
    day = world.any_day()
    at = int(day * DAY + rng.uniform(0, 5) * HOUR)
    if rng.random() < 0.4:
        receiver = world.pick_merchant(at, ["hospital", "travel"])
    else:
        receiver = world.pick_person(at, {person})
    amount = one_amount(rng, 5_000, 1.0, 100)
    out.add(at, person, receiver, amount, "night_emergency")


def _shopping_burst(world: World, out: Payments) -> None:
    rng = world.rng
    person, at = _someone(world)
    for _ in range(rng.integers(3, 9)):
        shop = world.pick_merchant(at, ["shopping", "food", "grocery", "travel"])
        out.add(at, person, shop, one_amount(rng, 900, 1.0), "shopping_burst")
        at += world.gap(12 * MINUTE)
