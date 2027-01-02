"""Prepares the database for the Power BI report: two summary views and one login.

The login can read the views and nothing else. The views leave out account numbers,
phones, payment IDs and notes, because a report file is easily passed around.
"""

import argparse

from psycopg import sql
from sqlalchemy import Engine

from transactiq.database import connect
from transactiq.insights import CHECKED_EVER, RISK_GROUP
from transactiq.settings import get_settings

READER = "transactiq_report"

DAYS = f"""
    CREATE VIEW reporting.days AS {CHECKED_EVER})
    SELECT day, count(*) AS payments,
           count(*) FILTER (WHERE in_queue AND decision IS NULL) AS left_unchecked,
           count(*) FILTER (WHERE decision = 'fraud') AS fraud,
           count(*) FILTER (WHERE decision = 'safe') AS safe,
           count(*) FILTER (WHERE decision = 'not_sure') AS not_sure
    FROM checked GROUP BY day
"""

DECIDED_PAYMENTS = f"""
    CREATE VIEW reporting.decided_payments AS {CHECKED_EVER})
    SELECT c.day, extract(hour FROM c.paid_at AT TIME ZONE 'Asia/Kolkata')::int AS hour,
           c.amount, initcap(a.category) AS paid_to,
           CASE c.decision WHEN 'fraud' THEN 'Fraud' WHEN 'safe' THEN 'Safe'
                           ELSE 'Not sure' END AS decision,
           CASE WHEN c.score_seen IS NULL THEN 'Not scored'
                ELSE {RISK_GROUP} END AS risk_when_decided
    FROM checked c JOIN accounts a ON a.account_id = c.receiver_id
    WHERE c.decision IS NOT NULL
"""


def prepare(engine: Engine, password: str, reader: str = READER) -> None:
    """Build the views again and set the reader's password. Safe to repeat."""
    name = sql.Identifier(reader)
    with engine.begin() as connection:
        database = connection.connection.driver_connection
        # Only a scrambled form of the password is sent, so it cannot end up in a log.
        scrambled = database.pgconn.encrypt_password(
            password.encode(), reader.encode(), b"scram-sha-256"
        ).decode()
        with database.cursor() as cursor:
            cursor.execute("DROP SCHEMA IF EXISTS reporting CASCADE")
            cursor.execute("CREATE SCHEMA reporting")
            cursor.execute(DAYS)
            cursor.execute(DECIDED_PAYMENTS)
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", [reader])
            if cursor.fetchone() is None:
                cursor.execute(sql.SQL("CREATE ROLE {}").format(name))
            for command in (
                "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE",
                "ALTER ROLE {} SET default_transaction_read_only = on",
                "ALTER ROLE {} SET statement_timeout = '60s'",
                "GRANT USAGE ON SCHEMA reporting TO {}",
                "GRANT SELECT ON ALL TABLES IN SCHEMA reporting TO {}",
            ):
                cursor.execute(sql.SQL(command).format(name))
            cursor.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    name, sql.Literal(scrambled)
                )
            )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Prepare data for the Power BI report")
    parser.parse_args(argv)
    settings = get_settings()
    password = settings.report_password.get_secret_value()
    if not password:
        parser.error("Add REPORT_PASSWORD=... to .env first, then run this again")
    if password == settings.postgres_password.get_secret_value():
        parser.error("REPORT_PASSWORD must differ from POSTGRES_PASSWORD")
    prepare(connect(settings.database_url()), password)
    print(f"Ready. In Power BI, sign in as {READER} with the password from .env")


if __name__ == "__main__":
    main()
