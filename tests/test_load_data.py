import pandas as pd
import pytest
from sqlalchemy import text

from transactiq import load_data, store
from transactiq.load_data import check_payments
from transactiq.scoring import RuleScorer


def payment(**changes) -> dict:
    good = {
        "payment_id": "P1",
        "paid_at": "2026-01-01 10:00:00+05:30",
        "sender_id": "A1",
        "receiver_id": "A2",
        "amount": 100.0,
        "device_id": "D1",
    }
    return good | changes


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"amount": None}, "missing value"),
        ({"device_id": None}, "missing value"),
        ({"paid_at": "yesterday-ish"}, "bad time"),
        ({"amount": -5.0}, "amount is not positive"),
        ({"amount": 0.0}, "amount is not positive"),
        ({"amount": 0.004}, "amount is not positive"),  # rounds to 0.00
        ({"amount": float("inf")}, "amount is too large"),
        ({"receiver_id": "A1"}, "pays itself"),
        ({"receiver_id": "A9"}, "unknown account"),
        ({"payment_id": "P0"}, "repeated payment ID"),
    ],
)
def test_bad_rows_are_rejected_with_a_reason(change, reason):
    rows = pd.DataFrame([payment(payment_id="P0"), payment(**change)])

    good, bad = check_payments(rows, {"A1", "A2"})

    assert good["payment_id"].tolist() == ["P0"]
    assert bad.tolist() == [reason]


def test_loading_twice_adds_nothing(engine, small_sim):
    for expected in (len(small_sim.payments), 0):
        store.save_accounts(engine, small_sim.accounts)
        assert store.save_payments(engine, small_sim.payments) == expected
        assert store.score_everything(engine, RuleScorer()) == expected

    status = store.status(engine)
    assert status["payments"] == len(small_sim.payments)
    assert status["not_scored"] == 0


def test_live_scores_match_bulk_scores(engine, small_sim):
    store.save_accounts(engine, small_sim.accounts)
    store.save_payments(engine, small_sim.payments)
    ids = small_sim.payments["payment_id"].iloc[-30:].tolist()
    sql = "SELECT payment_id, score, reasons FROM scores WHERE payment_id = ANY(:ids)"

    store.score_everything(engine, RuleScorer())
    bulk = {r["payment_id"]: r["score"] for r in store._rows(engine, sql, ids=ids)}
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM scores"))
    for payment_id in ids:
        store.score_payments(engine, RuleScorer(), [payment_id])
    live = {r["payment_id"]: r["score"] for r in store._rows(engine, sql, ids=ids)}

    assert len(live) == 30
    assert live == pytest.approx(bulk)


class NewScorer(RuleScorer):
    name = "new"

    def score(self, clues):
        return super().score(clues) / 2


def test_rescoring_replaces_every_score_and_leaves_no_gap(engine, small_sim):
    """A gap would let a running API fill it with the old scorer's numbers."""
    store.save_accounts(engine, small_sim.accounts)
    store.save_payments(engine, small_sim.payments)
    store.score_everything(engine, RuleScorer())

    class Watching(NewScorer):
        def score(self, clues):
            assert store.status(engine)["not_scored"] == 0
            return super().score(clues)

    changed = store.score_everything(engine, Watching(), replace=True)

    assert changed == len(small_sim.payments)
    sql = "SELECT scorer, count(*) AS n FROM scores GROUP BY scorer"
    assert store._rows(engine, sql) == [{"scorer": "new", "n": changed}]


def test_a_new_model_is_noticed(engine, small_sim):
    store.save_accounts(engine, small_sim.accounts)
    store.save_payments(engine, small_sim.payments)
    assert not store.scored_by_others(engine, RuleScorer())  # nothing scored yet
    store.score_everything(engine, RuleScorer())

    assert not store.scored_by_others(engine, RuleScorer())
    assert store.scored_by_others(engine, NewScorer())


def test_loading_with_a_new_model_scores_everything_again(
    engine, small_sim, tmp_path, monkeypatch
):
    for name in ("payments", "accounts"):
        getattr(small_sim, name).to_csv(tmp_path / f"{name}.csv", index=False)
    monkeypatch.setattr(load_data, "connect", lambda url: engine)
    for scorer in (RuleScorer(), NewScorer()):
        monkeypatch.setattr(load_data, "get_scorer", lambda scorer=scorer: scorer)
        load_data.main(["--data", str(tmp_path)])

        names = store._rows(engine, "SELECT DISTINCT scorer FROM scores")
        assert names == [{"scorer": scorer.name}]
