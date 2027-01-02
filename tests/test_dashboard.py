"""Runs the real screens against the real API code, without a browser."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from streamlit.testing.v1 import AppTest

from transactiq.api import create_app
from transactiq.dashboard import client as dashboard_client
from transactiq.dashboard.follow_page import money_map
from transactiq.scoring import RuleScorer

APP = "src/transactiq/dashboard/app.py"


@pytest.fixture
def api(loaded, monkeypatch):
    with loaded.begin() as connection:
        connection.execute(text("DELETE FROM decisions"))
    with TestClient(create_app(loaded, RuleScorer(), retry_seconds=0)) as api:
        monkeypatch.setattr(dashboard_client, "_http", api)
        yield api


@pytest.fixture
def first(api, last_day) -> dict:
    day = str(last_day.date())
    return api.get("/queue/to-check", params={"day": day}).json()[0]


def open_app(**state) -> AppTest:
    app = AppTest.from_file(f"../{APP}", default_timeout=30)
    for key, value in state.items():
        app.session_state[key] = value
    app.run()
    assert not app.exception
    return app


def test_queue_shows_the_three_tabs(api, first):
    app = open_app()

    assert app.title[0].value == "Payments to review"
    labels = [tab.label for tab in app.tabs]
    assert labels[0].startswith("To check (")
    assert labels[1:] == ["Check again (0)", "Done (0)"]
    assert app.dataframe[0].value["Risk"].iloc[0] == first["score"]


def test_deciding_saves_the_note_and_opens_the_next_payment(api, first, last_day):
    app = open_app(payment_id=first["payment_id"], chosen_day=str(last_day.date()))
    # No run in between: a browser sends the note and the click together.
    app.text_area[0].set_value("Called the sender")
    app.button(key="decide-not_sure").click().run()

    assert not app.exception
    assert app.toast[0].value == "Saved as Not sure."
    assert app.session_state["payment_id"] != first["payment_id"]
    waiting = api.get("/queue/check-again").json()
    assert [(row["payment_id"], row["note"]) for row in waiting] == [
        (first["payment_id"], "Called the sender")
    ]


def test_details_show_both_sides_of_the_case(api, first):
    app = open_app(payment_id=first["payment_id"])

    headings = [heading.value for heading in app.subheader]
    assert headings[:3] == ["Why it looks risky", "Why it may be fine", "Your decision"]
    shown = " ".join(block.value for block in app.markdown)
    assert all(reason in shown for reason in first["reasons"]["for"])


def test_a_stopped_api_gives_a_clear_message(monkeypatch):
    import httpx

    nowhere = httpx.Client(base_url="http://127.0.0.1:9", timeout=1)
    monkeypatch.setattr(dashboard_client, "_http", nowhere)
    app = open_app()

    assert "not reachable" in app.error[0].value


def test_insights_explains_itself_when_nothing_is_decided(api):
    app = open_app(page="Insights")

    assert app.title[0].value == "Insights"
    assert "No decisions in this period" in app.info[0].value


def test_insights_counts_decisions(api, first):
    api.post(f"/payments/{first['payment_id']}/decisions", json={"decision": "fraud"})
    app = open_app(page="Insights")

    shown = {metric.label: metric.value for metric in app.metric}
    assert shown["Fraud found"] == "1"
    assert shown["Checks that were fraud"] == "100%"
    assert shown["Money in that fraud"] == f"₹{round(first['amount']):,}"


def test_choosing_insights_leaves_an_open_payment(api, first):
    app = open_app(payment_id=first["payment_id"])
    app.radio(key="page").set_value("Insights").run()

    assert app.title[0].value == "Insights"


def test_marking_fraud_fills_the_follow_the_money_page(api, last_day):
    app = open_app(page="Follow the money")
    assert "Nothing to follow yet" in app.info[0].value

    queue = api.get("/queue/to-check", params={"day": str(last_day.date())}).json()
    for row in queue:
        if row["receiver_category"] == "person":
            url = f"/payments/{row['payment_id']}/decisions"
            api.post(url, json={"decision": "fraud"})
    waiting = api.get("/follow-up").json()["payments"]
    app.run()

    assert not app.exception
    assert app.subheader[0].value.startswith(f"Check these next ({len(waiting)}")
    shown = app.dataframe[0].value
    assert shown["Main reason"].tolist() == [row["why"] for row in waiting]


def test_deciding_on_a_linked_payment_opens_the_next_linked_one(api, last_day):
    queue = api.get("/queue/to-check", params={"day": str(last_day.date())}).json()
    for row in queue:
        if row["receiver_category"] == "person":
            url = f"/payments/{row['payment_id']}/decisions"
            api.post(url, json={"decision": "fraud"})
    first, second = api.get("/follow-up").json()["payments"][:2]

    app = open_app(page="Follow the money", payment_id=first["payment_id"])
    app.button(key="decide-safe").click().run()

    assert not app.exception
    assert app.session_state["payment_id"] == second["payment_id"]


def test_the_money_map_adds_up_payments_between_the_same_two():
    flow = {"sender_id": "V1", "receiver_id": "M1", "amount": 1000, "kind": "fraud"}
    onward = {"sender_id": "M1", "receiver_id": "M2", "amount": 5, "kind": "to_check"}

    drawing = money_map([flow, flow, onward], "M1")

    assert '"V1" -> "M1" [label="₹2,000 in 2"' in drawing
    assert '"M1" -> "M2" [label="₹5", style=dashed]' in drawing
