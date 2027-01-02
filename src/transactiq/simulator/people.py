"""The simulated world: people, merchants, their habits and their phones.

Accounts are plain numbers here: people first, then merchants. The saved IDs are
shuffled, so the numbering cannot give anything away.
"""

from dataclasses import dataclass, field

import numpy as np

from transactiq.simulator.config import DAY, HOUR, MERCHANT_CATEGORIES, SimConfig

N_CONTACTS = 10
N_FAVOURITES = 12


@dataclass
class World:
    rng: np.random.Generator
    config: SimConfig
    opened_at: np.ndarray  # seconds from the start; negative means before it
    spend_scale: np.ndarray  # how large this person's usual amounts are
    daily_rate: np.ndarray
    usual_hour: np.ndarray
    contacts: np.ndarray
    favourites: np.ndarray
    category: np.ndarray  # one per merchant
    popularity: np.ndarray
    # (account, second): each starts a 24-hour spending limit
    registrations: list[tuple[int, int]] = field(default_factory=list)
    # account -> [(second, device)], for owners who changed phone
    phone_changes: dict[int, list[tuple[int, int]]] = field(default_factory=dict)
    # (account, from, to): the owner cannot pay during a takeover
    lockouts: list[tuple[int, int, int]] = field(default_factory=list)
    n_devices: int = 0

    @property
    def n_people(self) -> int:
        return self.config.n_people

    @property
    def n_accounts(self) -> int:
        return self.config.n_people + self.config.n_merchants

    @property
    def end(self) -> int:
        return self.config.n_days * DAY

    def new_device(self) -> int:
        self.n_devices += 1
        return self.n_devices - 1

    def change_phone(self, person: int, at: int) -> None:
        """The real owner moves to a new phone for good."""
        self.phone_changes.setdefault(person, []).append((at, self.new_device()))
        self.registrations.append((person, at))

    def merchants_in(self, category: str) -> np.ndarray:
        return self.n_people + np.flatnonzero(self.category == category)

    def pick_person(self, before: float, exclude: set[int] = frozenset()) -> int:
        """Any person whose account was open at `before`."""
        while True:
            person = int(self.rng.integers(self.n_people))
            if self.opened_at[person] < before and person not in exclude:
                return person

    def pick_contact(self, person: int, before: float) -> int:
        known = self.contacts[person]
        known = known[(self.opened_at[known] < before) & (known != person)]
        if len(known) == 0:
            return self.pick_person(before, {person})
        return int(self.rng.choice(known))

    def pick_merchant(self, before: float, categories: list[str]) -> int:
        """A merchant from these categories, busy ones more often."""
        options = np.flatnonzero(np.isin(self.category, categories))
        options = options[self.opened_at[self.n_people + options] < before]
        weights = self.popularity[options]
        return self.n_people + int(self.rng.choice(options, p=weights / weights.sum()))

    def own_time(self, person: int, day: int) -> int:
        """A moment on this day, near the person's usual hour."""
        hour = self.rng.normal(self.usual_hour[person], 3.5) % 24
        return int(day * DAY + hour * HOUR)

    def gap(self, typical: float, spread: float = 1.2) -> int:
        """Seconds until the next step. Usually near `typical`, sometimes far longer."""
        return int(self.rng.lognormal(0, spread) * typical) + 20

    def any_day(self) -> int:
        return int(self.rng.integers(self.config.n_days))


def build_world(config: SimConfig, rng: np.random.Generator) -> World:
    people, merchants = config.n_people, config.n_merchants

    names = list(MERCHANT_CATEGORIES)
    share = np.array([MERCHANT_CATEGORIES[name][0] for name in names])
    category = rng.choice(names, size=merchants, p=share / share.sum())
    category[: len(names)] = names  # every category exists, even in small runs
    pull = np.array([MERCHANT_CATEGORIES[name][3] for name in category])
    popularity = pull * rng.lognormal(0, 0.9, merchants)

    # Most accounts are old. About 1 in 15 opens during the simulated days.
    age_days = rng.exponential(900, people + merchants) + 1
    opened_at = -age_days * DAY
    new = rng.random(people + merchants) < 0.07
    opened_at[new] = rng.uniform(0, config.n_days * DAY, new.sum())
    first_of_each = slice(people, people + len(names))
    opened_at[first_of_each] = -age_days[first_of_each] * DAY

    world = World(
        rng=rng,
        config=config,
        opened_at=opened_at.astype(np.int64),
        spend_scale=rng.lognormal(0, 0.6, people),
        daily_rate=rng.gamma(2.5, 0.8, people),
        usual_hour=np.where(
            rng.random(people) < 0.12,
            rng.normal(23.5, 1.5, people),  # night owls and shift workers
            rng.normal(15, 3, people),
        ),
        contacts=rng.integers(people, size=(people, N_CONTACTS)),
        favourites=people
        + rng.choice(
            merchants,
            size=(people, N_FAVOURITES),
            p=popularity / popularity.sum(),
        ),
        category=category,
        popularity=popularity,
        n_devices=people + merchants,  # one starting device each
    )

    for account in np.flatnonzero(new[:people]):
        world.registrations.append((int(account), int(world.opened_at[account])))

    # Ordinary phone changes: about one person in eight over 90 days.
    changes = rng.random(people) < 0.0014 * config.n_days
    for person in np.flatnonzero(changes):
        at = int(rng.integers(world.end))
        if at > world.opened_at[person]:
            world.change_phone(int(person), at)
    return world
