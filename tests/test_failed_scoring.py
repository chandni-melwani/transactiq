import pandas as pd
from fastapi.testclient import TestClient
from helpers import new_payment

from transactiq import store
from transactiq.api import create_app
from transactiq.scoring import RuleScorer


class BrokenScorer(RuleScorer):
    """Fails until it is repaired."""

    broken = True

    def score(self, clues):
        if self.broken:
            raise RuntimeError("the model file is missing")
        return super().score(clues)


def test_failed_scoring_keeps_the_payment_and_is_retried(engine, small_sim):
    store.save_accounts(engine, small_sim.accounts)
    scorer = BrokenScorer()
    with TestClient(create_app(engine, scorer, retry_seconds=0)) as client:
        answer = client.post("/payments", json=new_payment(small_sim)).json()
        assert answer["scored"] is False
        assert client.get("/status").json()["not_scored"] == 1
        assert client.get("/payments/NEW1").json()["score"] is None  # not 0

        assert store.score_missing(engine, scorer) == {"scored": 0, "failed": 1}
        scorer.broken = False
        assert store.score_missing(engine, scorer) == {"scored": 1, "failed": 0}
        assert client.get("/status").json()["not_scored"] == 0


class FailsOnSmallAmounts(RuleScorer):
    def score(self, clues):
        if (clues["amount"] == 1).any():
            raise RuntimeError("cannot score this one")
        return super().score(clues)


def test_payments_that_always_fail_do_not_block_newer_ones(engine, small_sim):
    store.save_accounts(engine, small_sim.accounts)
    rows = [new_payment(small_sim, payment_id=f"BAD{i}", amount=1) for i in range(5)]
    good = new_payment(
        small_sim, payment_id="GOOD", paid_at="2026-01-21T10:00:00+05:30"
    )
    payments = pd.DataFrame([*rows, good])
    payments["paid_at"] = pd.to_datetime(payments["paid_at"], utc=True)
    store.save_payments(engine, payments)

    result = store.score_missing(engine, FailsOnSmallAmounts(), batch=2)

    assert result == {"scored": 1, "failed": 5}
