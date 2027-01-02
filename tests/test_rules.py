import pandas as pd
import pytest

from transactiq.clues import CLUES, NEVER
from transactiq.rules import RULES, rule_points, rule_score


def clues(**changes) -> pd.DataFrame:
    calm = dict.fromkeys(CLUES, 0.0) | {
        "amount": 200.0,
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
    return pd.DataFrame([calm | changes])


def test_an_ordinary_payment_gets_no_points():
    assert rule_points(clues()).to_numpy().sum() == 0
    assert rule_score(clues()).iloc[0] < 1


def test_signs_of_takeover_add_up():
    one = rule_score(clues(phone_age_days=1.0)).iloc[0]
    three = rule_score(
        clues(phone_age_days=1.0, times_paid_receiver=0.0, amount_vs_usual=12.0)
    ).iloc[0]

    assert 0 < one < three <= 100


def test_score_never_passes_100():
    extreme = clues(
        phone_age_days=0.0,
        times_paid_receiver=0.0,
        amount=90_000.0,
        amount_vs_usual=50.0,
        usual_hour_share=0.0,
        sent_last_hour=9.0,
        receiver_age_days=1.0,
        receiver_new_senders=20.0,
        receiver_sender_jump=0.9,
        days_since_tiny=0.01,
        received_last_day=90_000.0,
        share_sent_on=1.0,
        receiver_share_sent_on=1.0,
    )

    assert (rule_points(extreme) > 0).to_numpy().all()
    assert rule_score(extreme).iloc[0] == pytest.approx(100)


def test_busy_shop_alone_is_not_suspicious():
    busy = clues(
        receiver_is_merchant=1.0, receiver_new_senders=80.0, receiver_sender_jump=0.05
    )

    assert rule_points(busy).to_numpy().sum() == 0


def test_every_rule_has_a_name_and_points():
    assert all(rule.name and rule.points > 0 for rule in RULES)
