"""The Power BI report may read summaries, and nothing else."""

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from transactiq import store
from transactiq.insights import insights
from transactiq.reporting import prepare

READER, PASSWORD = "transactiq_report_test", "it's only a test"


@pytest.fixture(scope="module")
def decided(loaded, last_day):
    day = last_day.date()
    choices = ["fraud", "safe", "not_sure"] * 4
    for row, decision in zip(store.to_check(loaded, day, 12), choices, strict=True):
        store.add_decision(loaded, row["payment_id"], decision, "a private note")
    changed = store.decided(loaded, ["safe"])[0]["payment_id"]
    store.add_decision(loaded, changed, "fraud", "")  # only the latest one counts
    prepare(loaded, PASSWORD, READER)
    yield loaded
    with loaded.begin() as connection:
        connection.execute(text("DROP SCHEMA reporting CASCADE"))
        connection.execute(text(f"DROP OWNED BY {READER}"))
        connection.execute(text(f"DROP ROLE {READER}"))


@pytest.fixture(scope="module")
def reader(decided):
    engine = create_engine(decided.url.set(username=READER, password=PASSWORD))
    yield engine
    engine.dispose()


def read(reader, view):
    with reader.connect() as connection:
        return pd.read_sql(text(f"SELECT * FROM reporting.{view}"), connection)


def test_the_report_matches_the_insights_page(decided, reader):
    page = insights(decided, days=1)
    days, payments = read(reader, "days"), read(reader, "decided_payments")
    last = days.sort_values("day").iloc[-1]

    assert last["fraud"] == page["totals"]["fraud"] == 5
    assert last["left_unchecked"] == page["totals"]["unchecked"]
    fraud = payments[payments["decision"] == "Fraud"]
    assert len(payments) == 12
    assert fraud["amount"].sum() == pytest.approx(page["totals"]["fraud_amount"])
    risk = payments[payments["decision"] != "Not sure"]["risk_when_decided"]
    expected = {row["risk"]: row["decided"] for row in page["by_risk"]}
    assert risk.value_counts().to_dict() == expected


def test_every_day_has_one_row(decided, reader, small_sim):
    days = read(reader, "days")
    assert days["day"].is_unique
    assert days["payments"].sum() == len(small_sim.payments)


def test_no_account_phone_or_note_is_shown(reader):
    columns = {*read(reader, "days").columns, *read(reader, "decided_payments").columns}
    private = {"sender_id", "receiver_id", "device_id", "note", "payment_id"}
    assert not columns & private


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM decisions",
        "SELECT * FROM payments",
        "DELETE FROM reporting.days",
        "CREATE TABLE reporting.mine (id int)",
        "CREATE TABLE public.mine (id int)",
    ],
)
def test_the_reader_can_do_nothing_else(reader, sql):
    with pytest.raises(DBAPIError), reader.begin() as connection:
        connection.execute(text("SET transaction_read_only = off"))
        connection.execute(text(sql))


def test_it_can_be_prepared_again_with_a_new_password(decided):
    prepare(decided, "another one", READER)
    engine = create_engine(decided.url.set(username=READER, password="another one"))
    assert len(read(engine, "days")) > 0
    engine.dispose()
    prepare(decided, PASSWORD, READER)
