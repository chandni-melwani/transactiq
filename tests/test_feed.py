import pandas as pd
import pytest
from fastapi.testclient import TestClient

from transactiq import feed, store
from transactiq.api import create_app
from transactiq.scoring import RuleScorer


@pytest.fixture
def half_loaded(engine, small_sim):
    """Everything except the last 30 payments."""
    store.save_accounts(engine, small_sim.accounts)
    store.save_payments(engine, small_sim.payments.iloc[:-30])
    store.score_everything(engine, RuleScorer())
    return engine


def test_feed_carries_on_after_the_newest_payment(half_loaded, small_sim):
    payments = small_sim.payments[store.PAYMENT_COLUMNS].sample(frac=1, random_state=0)
    with TestClient(create_app(half_loaded, RuleScorer(), retry_seconds=0)) as api:
        latest = api.get("/status").json()["latest_payment_at"]
        waiting = feed.payments_after(payments, latest)
        answers = list(feed.send(api, waiting))
        again = list(feed.send(api, waiting.tail(5)))

    assert waiting["paid_at"].is_monotonic_increasing
    assert sum(answer["new"] for answer in answers) == 30
    assert all(answer["scored"] for answer in answers)
    assert not any(answer["new"] for answer in again)
    assert store.status(half_loaded)["payments"] == len(payments)


def test_live_scores_equal_bulk_scores(half_loaded, small_sim):
    payments = small_sim.payments[store.PAYMENT_COLUMNS]
    with TestClient(create_app(half_loaded, RuleScorer(), retry_seconds=0)) as api:
        list(feed.send(api, payments.tail(30)))
    sql = "SELECT payment_id, score FROM scores ORDER BY payment_id"
    live = store._rows(half_loaded, sql)

    store.score_everything(half_loaded, RuleScorer(), replace=True)

    assert live == store._rows(half_loaded, sql)


def test_a_refused_payment_does_not_stop_the_feed(half_loaded, small_sim):
    payments = small_sim.payments[store.PAYMENT_COLUMNS].tail(2).copy()
    payments.iloc[0, payments.columns.get_loc("sender_id")] = "NOBODY"
    with TestClient(create_app(half_loaded, RuleScorer(), retry_seconds=0)) as api:
        answers = list(feed.send(api, payments))

    assert [answer["new"] for answer in answers] == [False, True]


def test_everything_is_sent_to_an_empty_app():
    payments = pd.DataFrame({"paid_at": pd.to_datetime(["2026-01-02", "2026-01-01"])})
    assert feed.payments_after(payments, None)["paid_at"].is_monotonic_increasing
