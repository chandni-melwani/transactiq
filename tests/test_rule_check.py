import numpy as np
import pytest

from transactiq.rule_check import (
    MAX_RECALL_ALL,
    MAX_RECALL_ONE_SCAM,
    MAX_RECALL_WHEN_PRECISE,
    best_when_precise,
    chance_checked,
    check_rules,
    summarise,
)
from transactiq.simulator import SimConfig, simulate


def test_top_payments_are_picked_per_day():
    day = np.array([1, 1, 1, 2, 2, 2])
    score = np.array([3.0, 2.0, 1.0, 9.0, 8.0, 7.0])

    assert chance_checked(score, day, k=1).tolist() == [1, 0, 0, 1, 0, 0]


def test_tied_payments_share_the_remaining_checks():
    score = np.array([5.0, 1.0, 1.0, 1.0, 1.0])

    chance = chance_checked(score, np.ones(5), k=3)

    assert chance.tolist() == [1, 0.5, 0.5, 0.5, 0.5]


def test_precise_rule_finds_a_giveaway():
    is_fraud = np.array([1, 1, 0, 0, 1])
    score = np.array([9.0, 9.0, 9.0, 1.0, 0.0])

    recall, precision = best_when_precise(score, is_fraud, min_precision=0.5)

    assert recall == pytest.approx(1.0)  # flagging everything is 3 right out of 5
    assert precision == pytest.approx(0.6)
    recall, precision = best_when_precise(score, is_fraud, min_precision=0.65)
    assert (recall, precision) == pytest.approx((2 / 3, 2 / 3))


def test_precise_rule_returns_zero_when_none_is_good_enough():
    assert best_when_precise(np.arange(4.0), np.array([1, 0, 0, 0]), 0.5) == (0, 0)


def test_a_planted_giveaway_fails_the_check():
    """The check must be able to fail, or passing it means nothing."""
    sim = simulate(SimConfig(seed=5, n_people=300, n_merchants=40, n_days=45))
    fraud = sim.labels["is_fraud"] == 1
    sim.payments.loc[fraud, "amount"] = 99_999.0

    summary = summarise(check_rules(sim, first_day=10, last_day=40))

    assert not summary["passes"].all()


def test_no_single_rule_catches_nearly_all_fraud():
    summary = summarise(check_rules(simulate())).set_index("check")

    assert summary.loc["all fraud", "recall"] <= MAX_RECALL_ALL
    assert summary.loc["precise rule", "recall"] <= MAX_RECALL_WHEN_PRECISE
    one_scam = summary.drop(index=["all fraud", "precise rule"])
    assert len(one_scam) == 4
    assert (one_scam["recall"] <= MAX_RECALL_ONE_SCAM).all()
