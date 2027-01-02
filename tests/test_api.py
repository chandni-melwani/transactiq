import pytest
from fastapi.testclient import TestClient
from helpers import new_payment
from sqlalchemy import text

from transactiq.api import create_app
from transactiq.scoring import RuleScorer


@pytest.fixture
def client(loaded):
    """A fresh start for each test: no decisions and no new payments."""
    with loaded.begin() as connection:
        connection.execute(text("DELETE FROM decisions"))
        for table in ("scores", "payments"):
            sql = f"DELETE FROM {table} WHERE payment_id LIKE 'NEW%'"
            connection.execute(text(sql))
    with TestClient(create_app(loaded, RuleScorer(), retry_seconds=0)) as client:
        yield client


@pytest.fixture
def day(last_day) -> str:
    return str(last_day.date())


def decide(client, payment_id, decision, note=""):
    return client.post(
        f"/payments/{payment_id}/decisions", json={"decision": decision, "note": note}
    )


def test_queue_is_the_days_riskiest_payments_in_order(client, day):
    queue = client.get("/queue/to-check", params={"day": day, "limit": 20}).json()

    scores = [row["score"] for row in queue]
    assert len(queue) == 20
    assert scores == sorted(scores, reverse=True)
    assert [row["place"] for row in queue] == list(range(1, 21))
    assert all(row["reasons"]["for"] for row in queue[:5])


def test_default_queue_never_passes_100(client, day):
    assert len(client.get("/queue/to-check", params={"day": day}).json()) <= 100


def test_answers_are_never_shown_to_the_analyst(client, day):
    first = client.get("/queue/to-check", params={"day": day}).json()[0]
    details = client.get(f"/payments/{first['payment_id']}").json()

    for hidden in ("is_fraud", "scam_type", "story"):
        assert f"'{hidden}'" not in str(details)


def test_deciding_removes_a_payment_without_adding_another(client, day):
    params = {"day": day, "limit": 10}
    before = client.get("/queue/to-check", params=params).json()

    assert (
        decide(client, before[0]["payment_id"], "fraud", "new phone").status_code == 201
    )

    after = client.get("/queue/to-check", params=params).json()
    assert [r["payment_id"] for r in after] == [r["payment_id"] for r in before[1:]]
    done = client.get("/queue/done").json()
    assert [(r["payment_id"], r["note"]) for r in done] == [
        (before[0]["payment_id"], "new phone")
    ]


def test_not_sure_waits_in_check_again_until_decided(client, day):
    target = client.get("/queue/to-check", params={"day": day}).json()[0]["payment_id"]

    decide(client, target, "not_sure", "call the sender")
    waiting = client.get("/queue/check-again").json()
    assert [(r["payment_id"], r["note"]) for r in waiting] == [
        (target, "call the sender")
    ]
    decide(client, target, "safe")
    assert client.get("/queue/check-again").json() == []
    assert client.get("/queue/done").json()[0]["decision"] == "safe"


def test_a_changed_decision_keeps_the_old_one(client, day):
    target = client.get("/queue/to-check", params={"day": day}).json()[0]["payment_id"]
    decide(client, target, "safe", "first look")
    decide(client, target, "fraud", "second look")

    history = client.get(f"/payments/{target}").json()["decisions"]
    assert [(d["decision"], d["note"]) for d in history] == [
        ("fraud", "second look"),
        ("safe", "first look"),
    ]
    assert history[0]["score"] is not None


def test_details_show_both_histories_from_before_the_payment(client, day):
    target = client.get("/queue/to-check", params={"day": day}).json()[0]["payment_id"]
    details = client.get(f"/payments/{target}").json()

    assert details["sender"]["account_id"] == details["sender_id"]
    for side in ("sender_history", "receiver_history"):
        assert all(r["paid_at"] <= details["paid_at"] for r in details[side])
        assert target not in [r["payment_id"] for r in details[side]]


def test_related_payments_share_an_account_or_phone(client, loaded, day):
    checked = 0
    for row in client.get("/queue/to-check", params={"day": day}).json()[:30]:
        details = client.get(f"/payments/{row['payment_id']}").json()
        ours = {details["sender_id"], details["receiver_id"]}
        for other in details["related"]:
            assert ours & {other["sender_id"], other["receiver_id"]}
            checked += 1
    assert checked > 0


def test_new_payment_is_saved_and_scored(client, small_sim):
    answer = client.post("/payments", json=new_payment(small_sim))

    assert answer.status_code == 201
    assert answer.json() == {"payment_id": "NEW1", "new": True, "scored": True}
    assert client.get("/payments/NEW1").json()["score"] is not None
    again = client.post("/payments", json=new_payment(small_sim)).json()
    assert again["new"] is False


@pytest.mark.parametrize(
    "bad",
    [
        {"amount": 0},
        {"amount": -10},
        {"receiver_id": "NOBODY"},
        {"paid_at": "2026-01-10T10:00:00"},  # no time zone
        {"paid_at": "2999-01-01T10:00:00+05:30"},
    ],
)
def test_bad_payments_are_refused(client, small_sim, bad):
    answer = client.post("/payments", json=new_payment(small_sim, **bad))

    assert answer.status_code == 422
    assert client.get("/payments/NEW1").status_code == 404


def test_unknown_payment_and_bad_decision_are_refused(client, day):
    target = client.get("/queue/to-check", params={"day": day}).json()[0]["payment_id"]

    assert client.get("/payments/NOPE").status_code == 404
    assert decide(client, "NOPE", "fraud").status_code == 404
    assert decide(client, target, "maybe").status_code == 422


@pytest.mark.parametrize(
    "bad",
    [{"amount": 0.004}, {"payment_id": "'><img src=x>"}, {"device_id": "a\0b"}],
)
def test_values_the_database_or_screen_cannot_hold_are_refused(client, small_sim, bad):
    payment = new_payment(small_sim, **bad)
    assert client.post("/payments", json=payment).status_code == 422
