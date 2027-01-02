"""The PostgreSQL tables. Created on first use; there are no migrations yet."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    URL,
    CheckConstraint,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    Numeric,
    create_engine,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    account_id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str]
    category: Mapped[str]
    opened_on: Mapped[date]


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_is_positive"),
        CheckConstraint("sender_id <> receiver_id", name="not_to_self"),
        Index("payments_by_time", "paid_at"),
        Index("payments_by_sender", "sender_id", "paid_at"),
        Index("payments_by_receiver", "receiver_id", "paid_at"),
    )

    payment_id: Mapped[str] = mapped_column(primary_key=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sender_id: Mapped[str] = mapped_column(ForeignKey("accounts.account_id"))
    receiver_id: Mapped[str] = mapped_column(ForeignKey("accounts.account_id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    device_id: Mapped[str]


class Score(Base):
    """A payment with no row here is "not scored yet". It is never given a 0."""

    __tablename__ = "scores"

    payment_id: Mapped[str] = mapped_column(
        ForeignKey("payments.payment_id"), primary_key=True
    )
    score: Mapped[float]
    scorer: Mapped[str]
    # Saved for the highest scores of each day. Others are worked out when opened.
    reasons: Mapped[dict | None] = mapped_column(JSONB)
    scored_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Decision(Base):
    """Only ever added to, so the history of a changed decision is kept."""

    __tablename__ = "decisions"
    __table_args__ = (
        CheckConstraint(
            "decision IN ('fraud', 'safe', 'not_sure')", name="known_decision"
        ),
        Index("decisions_by_payment", "payment_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[str] = mapped_column(ForeignKey("payments.payment_id"))
    decision: Mapped[str]
    note: Mapped[str] = mapped_column(default="")
    score: Mapped[float | None]  # what the analyst saw at the time
    scorer: Mapped[str | None]
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def connect(url: URL) -> Engine:
    """Open the database, creating any missing tables."""
    engine = create_engine(
        url, pool_pre_ping=True, connect_args={"options": "-c timezone=utc"}
    )
    Base.metadata.create_all(engine)
    return engine
