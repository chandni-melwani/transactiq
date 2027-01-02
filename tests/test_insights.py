"""Checks the SQL against numbers worked out by hand on a few payments."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from transactiq import demo, store
from transactiq.api import create_app
from transactiq.insights import insights
from transactiq.scoring import RuleScorer


@pytest.fixture
def small_db(engine):
    """Three people and a shop. Days are 1, 2 and 3 March, in India."""
    accounts = pd.DataFrame(
        {
            "account_id": ["A1", "A2", "A3", "S1"],
            "kind": ["person"] * 3 + ["merchant"],
            "category": ["person"] * 3 + ["grocery"],
            "opened_on": ["2024-01-01"] * 4,
        }
    )
    rows = [
        ("P1", "2026-03-01 10:00", "A1", "A3", 100),
        ("P2", "2026-03-02 00:10", "A1", "A3", 1_000),  # still 1 March in UTC
        ("P3", "2026-03-02 12:00", "A2", "A3", 2_000),
        ("P4", "2026-03-02 13:00", "A2", "S1", 50),
        ("P5", "2026-03-03 23:50", "A1", "S1", 70),
        ("P6", "2026-03-03 09:00", "A2", "A3", 30),
    ]
    columns = ["payment_id", "paid_at", "sender_id", "receiver_id", "amount"]
    payments = pd.DataFrame(rows, columns=columns).assign(device_id="D1")
    payments["paid_at"] = pd.to_datetime(payments["paid_at"]).dt.tz_localize(
        "Asia/Kolkata"
    )
    store.save_accounts(engine, accounts)
    store.save_payments(engine, payments)
    store.score_everything(engine, RuleScorer())
    return engine


def decide(engine, **decisions):
    for payment_id, decision in decisions.items():
        assert store.add_decision(engine, payment_id, decision, "")


def test_totals_by_hand(small_db):
    decide(small_db, P1="fraud", P2="fraud", P3="fraud", P4="safe", P5="not_sure")

    found = insights(small_db, days=2)

    assert (str(found["from_day"]), str(found["to_day"])) == (
        "2026-03-02",
        "2026-03-03",
    )
    assert found["totals"] == {
        "fraud": 2,
        "safe": 1,
        "not_sure": 1,
        "fraud_amount": 3_000,
        "unchecked": 1,
    }
    assert found["totals_before"]["fraud"] == 1
    assert found["totals_before"]["fraud_amount"] == 100


def test_days_follow_indian_midnight(small_db):
    by_day = insights(small_db, days=3)["by_day"]

    assert [(str(row["day"]), row["payments"]) for row in by_day] == [
        ("2026-03-01", 1),
        ("2026-03-02", 3),
        ("2026-03-03", 2),
    ]


def test_a_changed_decision_counts_once_with_its_latest_value(small_db):
    decide(small_db, P3="fraud")
    decide(small_db, P3="safe")

    totals = insights(small_db, days=3)["totals"]
    assert (totals["fraud"], totals["safe"]) == (0, 1)


def test_risk_groups_use_the_score_the_analyst_saw(small_db):
    decide(small_db, P2="fraud", P3="safe", P5="not_sure")
    with small_db.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE decisions SET score = CASE payment_id "
            "WHEN 'P2' THEN 80 WHEN 'P3' THEN 79.9 ELSE 99 END"
        )

    by_risk = insights(small_db, days=3)["by_risk"]
    assert [(row["risk"], row["decided"], row["fraud_share"]) for row in by_risk] == [
        ("80-100", 1, 1.0),
        ("65-79", 1, 0.0),
    ]


def test_repeat_receivers_need_two_frauds(small_db):
    decide(small_db, P2="fraud", P3="fraud", P4="fraud")

    (only,) = insights(small_db, days=3)["repeat_receivers"]
    assert (only["receiver_id"], only["fraud"], only["senders"]) == ("A3", 2, 2)
    assert only["fraud_amount"] == 3_000
    assert only["unchecked"] == 2  # P1 and P6


def test_receiver_types(small_db):
    decide(small_db, P2="fraud", P4="safe")

    rows = insights(small_db, days=3)["by_receiver_type"]
    assert [(r["category"], r["decided"], r["fraud"]) for r in rows] == [
        ("person", 1, 1),
        ("grocery", 1, 0),
    ]


def test_an_unscored_payment_is_not_called_unchecked(small_db):
    with small_db.begin() as connection:
        connection.exec_driver_sql("DELETE FROM scores WHERE payment_id = 'P6'")

    assert insights(small_db, days=3)["totals"]["unchecked"] == 5


def test_an_empty_database_gives_nothing(engine):
    assert insights(engine, days=7) is None
    with TestClient(create_app(engine, RuleScorer(), retry_seconds=0)) as api:
        assert api.get("/insights").json() is None
        assert api.get("/insights", params={"days": 0}).status_code == 422


def test_demo_decisions_leave_the_newest_day_and_can_be_removed(small_db):
    decide(small_db, P1="safe")

    made = demo.decide_past_days(small_db, {"P2", "P3"}, n_days=5)

    assert made == 3  # P2, P3 and P4: P1 was decided and P5, P6 are on the newest day
    assert demo.remove(small_db) == 3
    assert [row["payment_id"] for row in store.decided(small_db, ["safe"])] == ["P1"]
