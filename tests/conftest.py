import os

import pandas as pd
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from transactiq import store
from transactiq.database import Base, connect
from transactiq.scoring import RuleScorer
from transactiq.settings import get_settings
from transactiq.simulator import SimConfig, simulate


@pytest.fixture(scope="session")
def small_sim():
    return simulate(SimConfig(seed=5, n_people=100, n_merchants=40, n_days=20))


@pytest.fixture(scope="session")
def test_engine():
    """A separate test database, so tests never touch the app's data."""
    settings = get_settings()
    # Set TEST_DB to run groups of tests side by side without sharing tables.
    name = os.environ.get("TEST_DB", f"{settings.postgres_db}_test")
    if "_test" not in name:
        pytest.exit(f"TEST_DB is {name}. Tests empty it, so its name needs _test in it")
    admin = create_engine(settings.database_url(), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            sql = text("SELECT 1 FROM pg_database WHERE datname = :name")
            if not connection.execute(sql, {"name": name}).scalar():
                connection.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError:
        if os.environ.get("CI"):
            raise
        pytest.skip(
            "PostgreSQL is not running. Start it: docker compose up -d --wait db"
        )
    finally:
        admin.dispose()
    engine = connect(settings.database_url(name))
    yield engine
    engine.dispose()


def empty(engine) -> None:
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))


@pytest.fixture
def engine(test_engine):
    """The test database, emptied before each test."""
    empty(test_engine)
    return test_engine


@pytest.fixture(scope="module")
def loaded(test_engine, small_sim):
    """The test database with scored payments, loaded once for a whole file.

    Do not use this and `engine` in the same test file.
    """
    empty(test_engine)
    store.save_accounts(test_engine, small_sim.accounts)
    store.save_payments(test_engine, small_sim.payments)
    store.score_everything(test_engine, RuleScorer())
    return test_engine


@pytest.fixture(scope="session")
def last_day(small_sim) -> pd.Timestamp:
    return small_sim.payments["paid_at"].max().normalize()
