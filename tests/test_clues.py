import pandas as pd
import pytest

from transactiq.clues import CLUES, NEVER, build_clues
from transactiq.simulator import SimConfig, simulate


@pytest.fixture(scope="module")
def sim():
    return simulate(SimConfig(seed=5, n_people=100, n_merchants=40, n_days=20))


@pytest.fixture
def example():
    start = pd.Timestamp("2026-01-01 10:00", tz="Asia/Kolkata")
    payments = pd.DataFrame(
        {
            "payment_id": ["P1", "P2", "P3", "P4"],
            "paid_at": [start + pd.Timedelta(hours=h) for h in [0, 1, 2, 30]],
            "sender_id": ["A1", "A1", "A2", "A1"],
            "receiver_id": ["A2", "A2", "A3", "A3"],
            "amount": [100.0, 300.0, 200.0, 800.0],
            "device_id": ["D1", "D1", "D2", "D3"],
        }
    )
    accounts = pd.DataFrame(
        {
            "account_id": ["A1", "A2", "A3"],
            "kind": ["person", "person", "merchant"],
            "category": ["person", "person", "food"],
            "opened_on": pd.to_datetime(["2025-12-01", "2025-12-22", "2025-12-31"]),
        }
    )
    return payments, accounts


def test_clue_values_on_a_tiny_example(example):
    clues = build_clues(*example)

    assert list(clues.columns) == CLUES
    assert clues["times_paid_receiver"].tolist() == [0, 1, 0, 0]
    assert clues["amount_vs_usual"].tolist() == pytest.approx([1, 3, 1, 4])
    assert clues["sent_last_day"].tolist() == [0, 1, 0, 0]
    assert clues["received_last_day"].tolist() == [0, 0, 400, 0]
    assert clues["share_sent_on"].tolist() == pytest.approx([0, 0, 0.5, 0])
    assert clues["receiver_new_senders"].tolist() == [0, 1, 0, 0]
    assert clues["receiver_age_days"].tolist() == [10, 10, 1, 2]
    assert clues["receiver_is_merchant"].tolist() == [0, 0, 1, 1]
    assert clues["phone_age_days"].tolist() == [NEVER, NEVER, NEVER, 0]


def test_receiver_that_empties_quickly_is_measured(example):
    payments, accounts = example
    later = payments.iloc[[0]].assign(
        payment_id="P5", paid_at=payments["paid_at"].iloc[2] + pd.Timedelta(hours=1)
    )

    clues = build_clues(pd.concat([payments, later]), accounts)

    # A2 had received 400 and already sent on 200.
    assert clues["receiver_share_sent_on"].iloc[-1] == pytest.approx(0.5)


def test_input_order_does_not_matter(sim):
    shuffled = sim.payments.sample(frac=1, random_state=1)

    clues = build_clues(shuffled, sim.accounts)

    expected = build_clues(sim.payments, sim.accounts)
    pd.testing.assert_frame_equal(clues.sort_index(), expected)


def test_clues_use_only_the_past(sim):
    ordered = sim.payments.sort_values(["paid_at", "payment_id"])
    half = len(ordered) // 2

    full = build_clues(ordered, sim.accounts).iloc[:half]
    early = build_clues(ordered.iloc[:half], sim.accounts)

    pd.testing.assert_frame_equal(full, early)


def test_two_accounts_histories_are_enough_for_live_scoring(sim):
    """The live app loads only the history of the two accounts involved."""
    everything = build_clues(sim.payments, sim.accounts)
    for row in sim.payments.iloc[-400::40].itertuples():
        pair = {row.sender_id, row.receiver_id}
        nearby = sim.payments[
            sim.payments["sender_id"].isin(pair)
            | sim.payments["receiver_id"].isin(pair)
        ]
        live = build_clues(nearby, sim.accounts)
        pd.testing.assert_series_equal(live.loc[row.Index], everything.loc[row.Index])
