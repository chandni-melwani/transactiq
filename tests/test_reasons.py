from transactiq.clues import CLUES, NEVER
from transactiq.reasons import describe, explain


def clues(**changes) -> dict[str, float]:
    calm = dict.fromkeys(CLUES, 0.0) | {
        "amount": 9_000.0,
        "amount_vs_usual": 1.0,
        "times_paid_receiver": 9.0,
        "usual_hour_share": 0.4,
        "sender_history": 100.0,
        "phone_age_days": NEVER,
        "days_since_tiny": NEVER,
        "days_since_tiny_to_receiver": NEVER,
        "receiver_age_days": 900.0,
        "sender_age_days": 900.0,
    }
    return calm | changes


def test_reasons_for_come_strongest_first():
    row = clues(phone_age_days=2.0, times_paid_receiver=0.0, amount_vs_usual=12.0)
    parts = {"times_paid_receiver": 10, "phone_age_days": 20, "amount_vs_usual": 15}

    assert explain(row, parts)["for"] == [
        "Sent from a phone first seen 2 days ago",
        "Amount is 12x this sender's average payment",
        "First payment to this receiver",
    ]


def test_reasons_against_are_given_too():
    against = explain(clues(), dict.fromkeys(CLUES, 0.0))["against"]

    assert "Sent from the sender's usual phone" in against
    assert "The sender has paid this receiver 9 times before" in against


def test_a_clue_that_did_not_raise_the_score_is_not_a_reason_for():
    assert explain(clues(phone_age_days=1.0), {"phone_age_days": 0.0})["for"] == []


def test_new_customers_are_not_called_unusual():
    """With almost no history, "3x their average" would be misleading."""
    assert (
        describe("amount_vs_usual", clues(sender_history=1, amount_vs_usual=5)) is None
    )


def test_every_clue_can_be_described_without_error():
    for value in (0.0, 0.5, 2.0, 50.0, 400.0, NEVER):
        for clue in CLUES:
            describe(clue, clues(**{clue: value}))
