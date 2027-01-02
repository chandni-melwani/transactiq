"""Checks the links by hand on a few payments, then through the API."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from tests.test_insights import decide
from transactiq import store
from transactiq.api import create_app
from transactiq.follow_up import follow_up, linked_payments, measure_trail
from transactiq.scoring import RuleScorer

# V1 is tricked into paying M1 10,000 at noon on 10 March. The rest is around that.
ROWS = [
    ("FRAUD", "2026-03-10 12:00", "V1", "M1", 10_000),
    ("ON", "2026-03-10 15:00", "M1", "M2", 8_000),  # money sent on
    ("SMALL", "2026-03-10 15:10", "M1", "S1", 150),  # everyday spending
    ("LARGER", "2026-03-10 15:20", "M1", "V3", 30_000),  # more than arrived
    ("LATE", "2026-03-11 13:00", "M1", "V3", 9_000),  # over a day later
    ("BEFORE", "2026-03-10 11:00", "M1", "V3", 9_000),
    ("VICTIM2", "2026-03-08 09:00", "V2", "M1", 700),  # same receiver, 2 days before
    ("OLD", "2026-03-05 09:00", "V3", "M1", 700),
    ("OTHER", "2026-03-10 12:30", "V2", "V3", 500),
]


@pytest.fixture
def payments():
    columns = ["payment_id", "paid_at", "sender_id", "receiver_id", "amount"]
    frame = pd.DataFrame(ROWS, columns=columns).assign(device_id="D1")
    frame["paid_at"] = pd.to_datetime(frame["paid_at"]).dt.tz_localize("Asia/Kolkata")
    return frame


@pytest.fixture
def db(engine, payments):
    people = ["V1", "V2", "V3", "M1", "M2"]
    accounts = pd.DataFrame(
        {
            "account_id": [*people, "S1"],
            "kind": ["person"] * 5 + ["merchant"],
            "category": ["person"] * 5 + ["grocery"],
            "opened_on": ["2024-01-01"] * 6,
        }
    )
    store.save_accounts(engine, accounts)
    store.save_payments(engine, payments)
    store.score_everything(engine, RuleScorer())
    return engine


def test_only_money_sent_on_and_others_who_paid_it_are_linked(payments):
    fraud = payments[payments["payment_id"] == "FRAUD"]

    found = linked_payments(payments, fraud).set_index("payment_id")

    assert found["why"].to_dict() == {"ON": "sent_on", "VICTIM2": "same_receiver"}
    assert found.loc["ON", "hours"] == 3
    assert found.loc["ON", "share"] == pytest.approx(0.8)
    assert found.loc["VICTIM2", "hours"] == -51


def test_confirmed_payments_are_not_suggested_again(payments):
    fraud = payments[payments["payment_id"].isin(["FRAUD", "ON"])]
    assert set(linked_payments(payments, fraud)["payment_id"]) == {"VICTIM2"}


def test_no_confirmed_fraud_means_nothing_to_follow(db, payments):
    assert linked_payments(payments, payments.iloc[:0]).empty
    assert follow_up(db) == {"payments": [], "accounts": [], "flows": []}


def test_the_list_explains_itself_and_shrinks_as_it_is_decided(db):
    decide(db, FRAUD="fraud")

    found = follow_up(db)

    assert [(row["payment_id"], row["why"]) for row in found["payments"]] == [
        ("ON", "Sent on 80% of fraud money 3 hours later"),
        ("VICTIM2", "Paid 2 days before fraud, to the same account"),
    ]
    assert found["accounts"] == [
        {"account_id": "M1", "fraud": 1, "amount": 10_000, "senders": 1}
    ]
    kinds = {row["payment_id"]: row["kind"] for row in found["flows"]}
    assert kinds == {"FRAUD": "fraud", "ON": "to_check", "VICTIM2": "to_check"}

    decide(db, ON="not_sure", VICTIM2="safe")
    assert follow_up(db)["payments"] == []


def test_a_shop_that_received_fraud_does_not_flag_its_customers(db):
    decide(db, SMALL="fraud")
    assert follow_up(db)["payments"] == []


def test_a_changed_mind_removes_the_trail(db):
    decide(db, FRAUD="fraud")
    decide(db, FRAUD="safe")
    assert follow_up(db)["payments"] == []


def test_the_api_gives_the_list(db):
    decide(db, FRAUD="fraud")
    with TestClient(create_app(db, RuleScorer(), retry_seconds=0)) as api:
        found = api.get("/follow-up").json()
    assert [row["payment_id"] for row in found["payments"]] == ["ON", "VICTIM2"]
    assert found["payments"][0]["receiver_category"] == "person"


def test_the_measurement_counts_only_payments_outside_the_top_100(payments):
    accounts = pd.DataFrame(
        {"account_id": ["V1", "V2", "V3", "M1", "M2"], "kind": "person"}
    )
    # 100 dull payments fill the top of the list, with the fraud above them.
    dull = pd.DataFrame(
        {
            "payment_id": [f"D{n}" for n in range(99)],
            "paid_at": payments["paid_at"].iloc[0],
            "sender_id": "V2",
            "receiver_id": "V3",
            "amount": 1.0,
            "device_id": "D1",
        }
    )
    every = pd.concat([payments, dull], ignore_index=True)
    scored = every[["payment_id"]].assign(day=1, is_fraud=0, score=0.0)
    scored.loc[scored["payment_id"].isin(["FRAUD", "ON"]), "is_fraud"] = 1
    scored.loc[scored["payment_id"].str.startswith("D"), "score"] = 1.0
    scored.loc[scored["payment_id"] == "FRAUD", "score"] = 2.0

    found = measure_trail(every, accounts, scored)

    assert found == {
        "days": 1,
        "all_fraud": 2,
        "in_top_100": 1,
        "extra_checks": 2,
        "found_by_trail": 1,
        "found_by_checking_more": 0,
    }
