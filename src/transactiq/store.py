"""Every database read and write. The API and the loader both use this."""

import io
import json
import logging
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
from sqlalchemy import Engine, text

from transactiq.clues import build_clues
from transactiq.reasons import explain
from transactiq.scoring import Scorer

log = logging.getLogger(__name__)

INDIA = ZoneInfo("Asia/Kolkata")
CHECKS_PER_DAY = 100
LARGEST_AMOUNT = 10_000_000  # rupees, far above any UPI limit
EXPLAINED_PER_DAY = 200  # reasons are saved for this many of each day's payments
PAYMENT_COLUMNS = [
    "payment_id",
    "paid_at",
    "sender_id",
    "receiver_id",
    "amount",
    "device_id",
]
ACCOUNT_COLUMNS = ["account_id", "kind", "category", "opened_on"]

LATEST_DECISIONS = """
    SELECT DISTINCT ON (payment_id) payment_id, decision, note, decided_at
    FROM decisions ORDER BY payment_id, id DESC
"""


def day_range(day: date) -> dict[str, datetime]:
    begin = datetime.combine(day, time(), INDIA)
    return {"begin": begin, "end": begin + timedelta(days=1)}


def _rows(engine: Engine, sql: str, **values) -> list[dict]:
    with engine.connect() as connection:
        return [dict(row) for row in connection.execute(text(sql), values).mappings()]


# --- saving ---------------------------------------------------------------


def _insert(
    engine: Engine, table: str, frame: pd.DataFrame, key: str, replace: bool = False
) -> int:
    """Insert rows in one step. Rows already there are kept, unless `replace`."""
    changes = ", ".join(f"{name} = excluded.{name}" for name in frame.columns)
    on_conflict = f"DO UPDATE SET {changes}" if replace else "DO NOTHING"
    columns = ", ".join(frame.columns)
    buffer = io.StringIO()
    frame.to_csv(buffer, index=False, header=False)
    connection = engine.raw_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"CREATE TEMP TABLE incoming ON COMMIT DROP AS "
                f"SELECT {columns} FROM {table} WITH NO DATA"
            )
            with cursor.copy(
                f"COPY incoming ({columns}) FROM STDIN WITH (FORMAT csv)"
            ) as copy:
                copy.write(buffer.getvalue())
            cursor.execute(
                f"INSERT INTO {table} ({columns}) SELECT {columns} FROM incoming "
                f"ON CONFLICT ({key}) {on_conflict}"
            )
            added = cursor.rowcount
        connection.commit()
        return added
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def save_accounts(engine: Engine, accounts: pd.DataFrame) -> int:
    return _insert(engine, "accounts", accounts[ACCOUNT_COLUMNS], "account_id")


def save_payments(engine: Engine, payments: pd.DataFrame) -> int:
    return _insert(engine, "payments", payments[PAYMENT_COLUMNS], "payment_id")


def known_accounts(engine: Engine, ids: set[str]) -> set[str]:
    sql = "SELECT account_id FROM accounts WHERE account_id = ANY(:ids)"
    return {row["account_id"] for row in _rows(engine, sql, ids=sorted(ids))}


# --- scoring --------------------------------------------------------------


def _history(
    engine: Engine, accounts: list[str] | None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Payments touching these accounts (or all), and everyone in them."""
    where = "WHERE sender_id = ANY(:ids) OR receiver_id = ANY(:ids)" if accounts else ""
    values = {"ids": accounts} if accounts else {}
    with engine.connect() as connection:
        payments = pd.read_sql(
            text(
                "SELECT payment_id, paid_at, sender_id, receiver_id, "
                f"amount::float8 AS amount, device_id FROM payments {where}"
            ),
            connection,
            params=values,
        )
        people = pd.read_sql(
            text("SELECT account_id, kind, category, opened_on FROM accounts"),
            connection,
        )
    payments["paid_at"] = pd.to_datetime(payments["paid_at"], utc=True)
    people["opened_on"] = pd.to_datetime(people["opened_on"])
    return payments, people


def unscored_ids(engine: Engine) -> list[str]:
    sql = """
        SELECT p.payment_id FROM payments p
        LEFT JOIN scores s USING (payment_id)
        WHERE s.payment_id IS NULL ORDER BY p.paid_at, p.payment_id
    """
    return [row["payment_id"] for row in _rows(engine, sql)]


def scored_by_others(engine: Engine, scorer: Scorer) -> bool:
    """Whether any saved score came from a different model."""
    sql = "SELECT EXISTS (SELECT 1 FROM scores WHERE scorer <> :name) AS found"
    return _rows(engine, sql, name=scorer.name)[0]["found"]


def _clues_for(engine: Engine, ids: list[str], everyone: bool) -> tuple:
    """Clues for these payments, from the full history of the accounts involved."""
    accounts = None
    if not everyone:
        sql = "SELECT sender_id, receiver_id FROM payments WHERE payment_id = ANY(:ids)"
        pairs = _rows(engine, sql, ids=ids)
        accounts = sorted({account for pair in pairs for account in pair.values()})
    payments, people = _history(engine, accounts)
    clues = build_clues(payments, people)
    wanted = payments["payment_id"].isin(ids)
    return payments[wanted], clues[wanted]


def _reasons(scorer: Scorer, clues: pd.DataFrame) -> dict:
    """Reasons for each row, keyed by the row's index."""
    rows = zip(
        clues.index,
        clues.to_dict("records"),
        scorer.parts(clues).to_dict("records"),
        strict=True,
    )
    return {index: explain(clue, part) for index, clue, part in rows}


def score_payments(
    engine: Engine,
    scorer: Scorer,
    ids: list[str],
    everyone: bool = False,
    replace: bool = False,
) -> int:
    """Score these payments and save the results. Raises if scoring fails."""
    if not ids:
        return 0
    payments, clues = _clues_for(engine, ids, everyone)
    score = scorer.score(clues)
    if score.isna().any():
        raise ValueError("The scorer returned an empty score")

    explained = score.index
    if everyone:
        day = payments["paid_at"].dt.tz_convert(INDIA).dt.date
        explained = score.groupby(day, group_keys=False).nlargest(EXPLAINED_PER_DAY)
        explained = explained.index
    reasons = _reasons(scorer, clues.loc[explained])
    frame = pd.DataFrame(
        {
            "payment_id": payments["payment_id"],
            "score": score.round(2),
            "scorer": scorer.name,
            "reasons": [
                json.dumps(reasons[row]) if row in reasons else None
                for row in score.index
            ],
        }
    )
    return _insert(engine, "scores", frame, "payment_id", replace)


def score_missing(engine: Engine, scorer: Scorer, batch: int = 200) -> dict[str, int]:
    """Retry everything not scored yet. One bad payment cannot block the rest."""
    scored = failed = 0
    waiting = unscored_ids(engine)
    for start in range(0, len(waiting), batch):
        ids = waiting[start : start + batch]
        try:
            scored += score_payments(engine, scorer, ids)
        except Exception:
            log.exception("Scoring %d payments at once failed", len(ids))
            for payment_id in ids:
                try:
                    scored += score_payments(engine, scorer, [payment_id])
                except Exception:
                    log.exception("Payment %s is still not scored", payment_id)
                    failed += 1
    return {"scored": scored, "failed": failed}


def score_everything(engine: Engine, scorer: Scorer, replace: bool = False) -> int:
    """Score the whole backlog in one go, or with `replace` every payment again."""
    if replace:
        rows = _rows(engine, "SELECT payment_id FROM payments")
        ids = [row["payment_id"] for row in rows]
    else:
        ids = unscored_ids(engine)
    return score_payments(engine, scorer, ids, everyone=True, replace=replace)


# --- reading --------------------------------------------------------------


def status(engine: Engine) -> dict:
    sql = """
        SELECT (SELECT count(*) FROM payments) AS payments,
               (SELECT count(*) FROM payments p WHERE NOT EXISTS
                 (SELECT 1 FROM scores s WHERE s.payment_id = p.payment_id)
               ) AS not_scored,
               (SELECT max(paid_at) FROM payments) AS latest_payment_at
    """
    return _rows(engine, sql)[0]


def days(engine: Engine) -> list[dict]:
    sql = """
        SELECT (paid_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
               count(*) AS payments
        FROM payments GROUP BY 1 ORDER BY 1 DESC
    """
    return _rows(engine, sql)


QUEUE_COLUMNS = """
    p.payment_id, p.paid_at, p.sender_id, p.receiver_id,
    p.amount::float8 AS amount, r.category AS receiver_category,
    s.score, s.reasons, d.decision, d.note, d.decided_at
"""


def to_check(engine: Engine, day: date, limit: int = CHECKS_PER_DAY) -> list[dict]:
    """The day's riskiest payments that nobody has decided on yet.

    The top `limit` is taken before removing decided ones, so finishing a payment
    shortens the list instead of pulling in a new one.
    """
    sql = f"""
        WITH top AS (
            SELECT p.payment_id, row_number() OVER (
                ORDER BY s.score DESC, p.amount DESC, p.payment_id) AS place
            FROM payments p JOIN scores s USING (payment_id)
            WHERE p.paid_at >= :begin AND p.paid_at < :end
            ORDER BY place LIMIT :limit
        ), latest AS ({LATEST_DECISIONS})
        SELECT top.place, {QUEUE_COLUMNS}
        FROM top JOIN payments p USING (payment_id) JOIN scores s USING (payment_id)
        JOIN accounts r ON r.account_id = p.receiver_id
        LEFT JOIN latest d USING (payment_id)
        WHERE d.decision IS NULL ORDER BY top.place
    """
    return _rows(engine, sql, limit=limit, **day_range(day))


def decided(engine: Engine, decisions: list[str], limit: int = 500) -> list[dict]:
    """Payments whose latest decision is one of these, newest decision first."""
    sql = f"""
        WITH latest AS ({LATEST_DECISIONS})
        SELECT {QUEUE_COLUMNS}
        FROM latest d JOIN payments p USING (payment_id)
        JOIN accounts r ON r.account_id = p.receiver_id
        LEFT JOIN scores s USING (payment_id)
        WHERE d.decision = ANY(:decisions) ORDER BY d.decided_at DESC LIMIT :limit
    """
    return _rows(engine, sql, decisions=decisions, limit=limit)


def payment_details(engine: Engine, scorer: Scorer, payment_id: str) -> dict | None:
    sql = """
        SELECT p.payment_id, p.paid_at, p.amount::float8 AS amount, p.device_id,
               p.sender_id, p.receiver_id, s.score, s.scorer, s.reasons
        FROM payments p LEFT JOIN scores s USING (payment_id)
        WHERE p.payment_id = :id
    """
    found = _rows(engine, sql, id=payment_id)
    if not found:
        return None
    payment = found[0]
    if payment["score"] is not None and payment["reasons"] is None:
        _, clues = _clues_for(engine, [payment_id], everyone=False)
        payment["reasons"] = next(iter(_reasons(scorer, clues).values()))

    accounts = _rows(
        engine,
        f"SELECT {', '.join(ACCOUNT_COLUMNS)} FROM accounts WHERE account_id = ANY(:i)",
        i=[payment["sender_id"], payment["receiver_id"]],
    )
    by_id = {account["account_id"]: account for account in accounts}
    return payment | {
        "sender": by_id[payment["sender_id"]],
        "receiver": by_id[payment["receiver_id"]],
        "sender_history": _account_history(engine, payment, payment["sender_id"]),
        "receiver_history": _account_history(engine, payment, payment["receiver_id"]),
        "related": _related(engine, payment),
        "decisions": _rows(
            engine,
            "SELECT decision, note, score, decided_at FROM decisions "
            "WHERE payment_id = :id ORDER BY id DESC",
            id=payment_id,
        ),
    }


def _account_history(engine: Engine, payment: dict, account: str) -> list[dict]:
    """The account's 30 payments before this one, in or out."""
    sql = """
        SELECT payment_id, paid_at, amount::float8 AS amount, device_id,
               CASE WHEN sender_id = :account THEN 'sent' ELSE 'received' END
                 AS direction,
               CASE WHEN sender_id = :account THEN receiver_id ELSE sender_id END
                 AS other_account
        FROM payments
        WHERE (sender_id = :account OR receiver_id = :account)
          AND paid_at <= :before AND payment_id <> :id
        ORDER BY paid_at DESC, payment_id LIMIT 30
    """
    return _rows(
        engine,
        sql,
        account=account,
        before=payment["paid_at"],
        id=payment["payment_id"],
    )


def _related(engine: Engine, payment: dict) -> list[dict]:
    """Other high-scoring payments within a week that share an account or phone.

    "High" means it would have made the top 100 on this payment's day.
    """
    sql = f"""
        WITH cutoff AS (
            SELECT coalesce(min(score), 0) AS score FROM (
                SELECT s.score FROM payments p JOIN scores s USING (payment_id)
                WHERE p.paid_at >= :begin AND p.paid_at < :end
                ORDER BY s.score DESC LIMIT {CHECKS_PER_DAY}) AS top
        ), latest AS ({LATEST_DECISIONS})
        SELECT p.payment_id, p.paid_at, p.sender_id, p.receiver_id,
               p.amount::float8 AS amount, s.score, d.decision
        FROM payments p JOIN scores s USING (payment_id)
        LEFT JOIN latest d USING (payment_id)
        WHERE p.payment_id <> :id AND s.score >= (SELECT score FROM cutoff)
          AND p.paid_at BETWEEN :week_before AND :week_after
          AND (p.sender_id IN (:sender, :receiver)
               OR p.receiver_id IN (:sender, :receiver) OR p.device_id = :device)
        ORDER BY s.score DESC, p.payment_id LIMIT 10
    """
    return _rows(
        engine,
        sql,
        id=payment["payment_id"],
        sender=payment["sender_id"],
        receiver=payment["receiver_id"],
        device=payment["device_id"],
        week_before=payment["paid_at"] - timedelta(days=7),
        week_after=payment["paid_at"] + timedelta(days=7),
        **day_range(payment["paid_at"].astimezone(INDIA).date()),
    )


# --- deciding -------------------------------------------------------------


def add_decision(engine: Engine, payment_id: str, decision: str, note: str) -> bool:
    """Add a decision. Returns False if there is no such payment."""
    sql = """
        INSERT INTO decisions (payment_id, decision, note, score, scorer)
        SELECT p.payment_id, :decision, :note, s.score, s.scorer
        FROM payments p LEFT JOIN scores s USING (payment_id)
        WHERE p.payment_id = :id
    """
    values = {"id": payment_id, "decision": decision, "note": note}
    with engine.begin() as connection:
        return connection.execute(text(sql), values).rowcount == 1
