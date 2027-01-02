"""Turns clues into plain sentences, for and against a payment being risky."""

from transactiq.clues import NEVER

RISKY, CALM = "for", "against"
MOST_SHOWN = 5


def _rupees(value: float) -> str:
    return f"₹{value:,.0f}"


def _ago(days: float) -> str:
    minutes = round(days * 24 * 60)
    if minutes < 60:
        return f"{max(minutes, 1)} min"
    if days < 2:
        return f"{round(days * 24)} hours"
    return f"{round(days)} days"


def describe(clue: str, c: dict[str, float]) -> tuple[str, str] | None:
    """(side, sentence) for one clue, or None when it says nothing useful."""
    known = c["sender_history"] >= 5
    value = c[clue]
    match clue:
        case "amount" if value < 500:
            return CALM, "The amount is small"
        case "amount_vs_usual" if known and value >= 2:
            return RISKY, f"Amount is {value:.0f}x this sender's average payment"
        case "amount_vs_usual" if known and value <= 1.5:
            return CALM, "The amount is normal for this sender"
        case "amount_vs_largest" if known and value > 1:
            return RISKY, "This is the sender's largest payment so far"
        case "times_paid_receiver" if value == 0:
            return RISKY, "First payment to this receiver"
        case "times_paid_receiver" if value >= 3:
            return CALM, f"The sender has paid this receiver {value:.0f} times before"
        case "phone_age_days" if value <= 7:
            if value == 0:
                return RISKY, "First payment from a new phone"
            return RISKY, f"Sent from a phone first seen {_ago(value)} ago"
        case "phone_age_days" if value == NEVER and known:
            return CALM, "Sent from the sender's usual phone"
        case "usual_hour_share" if c["sender_history"] >= 20 and value < 0.05:
            return RISKY, "The sender rarely pays at this time of day"
        case "usual_hour_share" if c["sender_history"] >= 20 and value >= 0.15:
            return CALM, "Normal time of day for this sender"
        case "sent_last_hour" if value >= 2:
            return RISKY, f"{value:.0f} other payments by the sender in the last hour"
        case "sent_last_day" if value >= 8:
            return RISKY, f"{value:.0f} other payments by the sender in the last day"
        case "days_since_tiny" if value <= 1 and c["amount"] >= 500:
            return RISKY, f"Follows a tiny payment made {_ago(value)} earlier"
        case "days_since_tiny_to_receiver" if value <= 1 and c["amount"] >= 500:
            return RISKY, "A tiny payment went to the same receiver just before"
        case "share_sent_on" if c["received_last_day"] >= 1_000 and value >= 0.3:
            return RISKY, (
                f"The sender got {_rupees(c['received_last_day'])} in the last day "
                f"and this sends on {min(value, 1):.0%} of it"
            )
        case "sender_age_days" if value < 30:
            return RISKY, f"The sender's account is {value:.0f} days old"
        case "receiver_age_days" if value < 30:
            return RISKY, f"The receiver's account is {value:.0f} days old"
        case "receiver_age_days" if value > 365:
            return CALM, f"The receiver's account is {value / 365:.0f} years old"
        case "receiver_sender_jump" if c["receiver_new_senders"] >= 2 and value >= 0.1:
            return RISKY, (
                f"The receiver has {c['receiver_new_senders']:.0f} new senders "
                "in the last day, far more than before"
            )
        case "receiver_share_sent_on" if (
            value >= 0.6
            and c["receiver_is_merchant"] == 0
            and c["receiver_received"] >= 500
        ):
            return RISKY, (
                f"The receiver quickly sent on {min(value, 1):.0%} of the money "
                "it got in the last 3 days"
            )
        case "receiver_is_merchant" if value == 1:
            return CALM, "The receiver is a business account"
    return None


def explain(clues: dict[str, float], parts: dict[str, float]) -> dict[str, list[str]]:
    """Reasons for one payment.

    `parts` says how much each clue pushed the score up or down. Reasons for come
    strongest first, and only from clues that really raised the score.
    """
    result: dict[str, list[str]] = {RISKY: [], CALM: []}
    lowest_first = sorted(parts.items(), key=lambda item: item[1])
    for clue, part in reversed(lowest_first):
        said = describe(clue, clues)
        if said and said[0] == RISKY and part > 0:
            result[RISKY].append(said[1])
    for clue, part in lowest_first:
        said = describe(clue, clues)
        if said and said[0] == CALM and part <= 0:
            result[CALM].append(said[1])
    return {side: texts[:MOST_SHOWN] for side, texts in result.items()}
