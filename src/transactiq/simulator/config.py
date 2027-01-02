"""Settings and names shared by the simulator."""

from dataclasses import dataclass

DAY = 86_400  # seconds
HOUR = 3_600
MINUTE = 60

# Rupees. Simplified from published UPI limits; banks can set lower ones.
PAYMENT_LIMIT = 100_000
HIGH_LIMIT = 500_000
HIGH_LIMIT_CATEGORIES = ["hospital", "education"]
NEW_PHONE_LIMIT = 5_000  # in total, for 24 hours after a phone is registered

SCAM_TYPES = ["account_takeover", "tricked_victim", "mule_account", "testing"]

# Innocent payments that look suspicious.
LOOKALIKE_STORIES = [
    "new_phone_hospital_bill",
    "rent_deposit",
    "id_check",
    "group_collection",
    "family_pass_on",
    "night_emergency",
    "shopping_burst",
]

# category: (share of merchants, typical amount, spread of amounts, popularity)
# Set so average payments are near published UPI averages (docs/DECISIONS.md).
MERCHANT_CATEGORIES = {
    "grocery": (0.34, 170, 0.8, 1.0),
    "food": (0.22, 120, 0.7, 1.0),
    "transport": (0.08, 70, 0.7, 2.0),
    "shopping": (0.14, 550, 0.9, 0.7),
    "utilities": (0.03, 500, 0.7, 2.5),
    "fuel": (0.05, 270, 0.6, 1.2),
    "hospital": (0.04, 650, 1.2, 1.5),
    "education": (0.04, 1_800, 1.0, 0.5),
    "travel": (0.06, 1_100, 1.0, 0.4),
}


@dataclass(frozen=True)
class SimConfig:
    """Size and seed. Scam and lookalike counts grow with people x days."""

    seed: int = 7
    n_people: int = 2_000
    n_merchants: int = 220
    n_days: int = 90
    start: str = "2026-01-01"

    def __post_init__(self) -> None:
        if self.n_people < 50 or self.n_merchants < 30 or self.n_days < 14:
            raise ValueError("Need at least 50 people, 30 merchants and 14 days")

    def scaled(self, count_at_default_size: int) -> int:
        size = self.n_people * self.n_days / (2_000 * 90)
        return max(3, round(count_at_default_size * size))
