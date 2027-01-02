"""SQL behind the Insights page. Every number counts each payment's latest decision."""

from datetime import timedelta

from sqlalchemy import Engine

from transactiq.store import CHECKS_PER_DAY, INDIA, _rows, day_range

# Every payment with its day, its place in that day's queue, and its latest decision if
# there is one. The Power BI report reads all days, and this page a chosen period.
CHECKED_EVER = f"""
    WITH latest AS (
        SELECT DISTINCT ON (payment_id) payment_id, decision, score
        FROM decisions ORDER BY payment_id, id DESC
    ), checked AS (
        SELECT p.payment_id, p.sender_id, p.receiver_id, p.paid_at,
               p.amount::float8 AS amount, d.decision, d.score AS score_seen,
               (p.paid_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
               s.score IS NOT NULL AND row_number() OVER (
                   PARTITION BY (p.paid_at AT TIME ZONE 'Asia/Kolkata')::date
                   ORDER BY s.score DESC NULLS LAST, p.amount DESC, p.payment_id
               ) <= {CHECKS_PER_DAY} AS in_queue
        FROM payments p
        LEFT JOIN scores s USING (payment_id)
        LEFT JOIN latest d USING (payment_id)
"""
CHECKED = CHECKED_EVER + "WHERE p.paid_at >= :begin AND p.paid_at < :end)"
RISK_GROUP = """
    CASE WHEN score_seen >= 80 THEN '80-100' WHEN score_seen >= 65 THEN '65-79'
         WHEN score_seen >= 50 THEN '50-64' ELSE 'Under 50' END
"""

TOTALS = """
    SELECT count(*) FILTER (WHERE decision = 'fraud') AS fraud,
           count(*) FILTER (WHERE decision = 'safe') AS safe,
           count(*) FILTER (WHERE decision = 'not_sure') AS not_sure,
           coalesce(sum(amount) FILTER (WHERE decision = 'fraud'), 0) AS fraud_amount,
           count(*) FILTER (WHERE in_queue AND decision IS NULL) AS unchecked
    FROM checked
"""

BY_DAY = """
    SELECT day, count(*) AS payments,
           count(*) FILTER (WHERE in_queue AND decision IS NULL) AS unchecked,
           count(decision) AS checked,
           count(*) FILTER (WHERE decision = 'fraud') AS fraud,
           coalesce(sum(amount) FILTER (WHERE decision = 'fraud'), 0) AS fraud_amount
    FROM checked GROUP BY day ORDER BY day
"""

# The score is the one the analyst saw, even if the payment was scored again later.
BY_RISK = f"""
    SELECT {RISK_GROUP} AS risk,
           count(*) AS decided,
           count(*) FILTER (WHERE decision = 'fraud') AS fraud,
           avg((decision = 'fraud')::int)::float8 AS fraud_share
    FROM checked
    WHERE decision IN ('fraud', 'safe') AND score_seen IS NOT NULL
    GROUP BY risk ORDER BY min(score_seen) DESC
"""

BY_RECEIVER_TYPE = """
    SELECT a.category, count(*) AS decided,
           count(*) FILTER (WHERE c.decision = 'fraud') AS fraud,
           coalesce(sum(c.amount) FILTER (WHERE c.decision = 'fraud'), 0)
             AS fraud_amount
    FROM checked c JOIN accounts a ON a.account_id = c.receiver_id
    WHERE c.decision IN ('fraud', 'safe')
    GROUP BY a.category ORDER BY fraud DESC, decided DESC, a.category
"""

REPEAT_RECEIVERS = """
    SELECT receiver_id, count(*) FILTER (WHERE decision = 'fraud') AS fraud,
           sum(amount) FILTER (WHERE decision = 'fraud') AS fraud_amount,
           count(DISTINCT sender_id) FILTER (WHERE decision = 'fraud') AS senders,
           max(paid_at) FILTER (WHERE decision = 'fraud') AS last_fraud_at,
           count(*) FILTER (WHERE in_queue AND decision IS NULL) AS unchecked
    FROM checked GROUP BY receiver_id
    HAVING count(*) FILTER (WHERE decision = 'fraud') >= 2
    ORDER BY fraud DESC, fraud_amount DESC, receiver_id LIMIT 10
"""


def insights(engine: Engine, days: int) -> dict | None:
    """Results for the last `days` days of payments, and totals for those before."""
    newest = _rows(engine, "SELECT max(paid_at) AS at FROM payments")[0]["at"]
    if newest is None:
        return None
    end = day_range(newest.astimezone(INDIA).date())["end"]
    begin = end - timedelta(days=days)
    period = {"begin": begin, "end": end}
    before = {"begin": begin - timedelta(days=days), "end": begin}
    return {
        "from_day": begin.date(),
        "to_day": (end - timedelta(days=1)).date(),
        "totals": _rows(engine, CHECKED + TOTALS, **period)[0],
        "totals_before": _rows(engine, CHECKED + TOTALS, **before)[0],
        "by_day": _rows(engine, CHECKED + BY_DAY, **period),
        "by_risk": _rows(engine, CHECKED + BY_RISK, **period),
        "by_receiver_type": _rows(engine, CHECKED + BY_RECEIVER_TYPE, **period),
        "repeat_receivers": _rows(engine, CHECKED + REPEAT_RECEIVERS, **period),
    }
