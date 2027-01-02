"""The API. The dashboard talks only to this, never to the database."""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import Engine, text

from transactiq import store
from transactiq.database import connect
from transactiq.follow_up import follow_up
from transactiq.insights import insights
from transactiq.scoring import Scorer, get_scorer
from transactiq.settings import get_settings

log = logging.getLogger(__name__)


# IDs are shown on screen, so nothing that could be read as HTML is allowed in them.
Id = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


class NewPayment(BaseModel):
    payment_id: Id
    paid_at: AwareDatetime
    sender_id: Id
    receiver_id: Id
    amount: float = Field(ge=0.01, le=store.LARGEST_AMOUNT, allow_inf_nan=False)
    device_id: Id


class NewDecision(BaseModel):
    decision: Literal["fraud", "safe", "not_sure"]
    note: str = Field(default="", max_length=1_000)


def create_app(
    engine: Engine | None = None,
    scorer: Scorer | None = None,
    retry_seconds: int | None = None,
) -> FastAPI:
    """Tests pass their own database and scorer. Normal use passes nothing."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = get_settings()
        app.state.engine = engine or connect(settings.database_url())
        app.state.scorer = scorer or get_scorer()
        every = settings.retry_seconds if retry_seconds is None else retry_seconds
        retry = asyncio.create_task(_keep_retrying(app, every)) if every else None
        yield
        if retry:
            retry.cancel()
        if engine is None:
            app.state.engine.dispose()

    app = FastAPI(title="TransactIQ", lifespan=lifespan)
    _add_routes(app)
    return app


async def _keep_retrying(app: FastAPI, every: int) -> None:
    """Payments that could not be scored are tried again until they can be."""
    while True:
        try:
            await asyncio.to_thread(
                store.score_missing, app.state.engine, app.state.scorer
            )
        except Exception:
            log.exception("Retrying unscored payments failed")
        await asyncio.sleep(every)


def get_engine(request: Request) -> Engine:
    return request.app.state.engine


def get_current_scorer(request: Request) -> Scorer:
    return request.app.state.scorer


Database = Annotated[Engine, Depends(get_engine)]
CurrentScorer = Annotated[Scorer, Depends(get_current_scorer)]


def _add_routes(app: FastAPI) -> None:
    @app.get("/health")
    def health(engine: Database) -> dict:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/status")
    def status(engine: Database, scorer: CurrentScorer) -> dict:
        return store.status(engine) | {"scorer": scorer.name}

    @app.get("/days")
    def days(engine: Database) -> list[dict]:
        return store.days(engine)

    @app.get("/queue/to-check")
    def to_check(
        engine: Database,
        day: date,
        limit: Annotated[int, Query(ge=1, le=500)] = store.CHECKS_PER_DAY,
    ) -> list[dict]:
        return store.to_check(engine, day, limit)

    @app.get("/queue/check-again")
    def check_again(engine: Database) -> list[dict]:
        return store.decided(engine, ["not_sure"])

    @app.get("/queue/done")
    def done(engine: Database) -> list[dict]:
        return store.decided(engine, ["fraud", "safe"])

    @app.get("/follow-up")
    def get_follow_up(engine: Database) -> dict:
        return follow_up(engine)

    @app.get("/insights")
    def get_insights(
        engine: Database, days: Annotated[int, Query(ge=1, le=90)] = 14
    ) -> dict | None:
        return insights(engine, days)

    @app.get("/payments/{payment_id}")
    def payment(engine: Database, scorer: CurrentScorer, payment_id: str) -> dict:
        found = store.payment_details(engine, scorer, payment_id)
        if found is None:
            raise HTTPException(404, "No such payment")
        return found

    @app.post("/payments", status_code=201)
    def add_payment(
        engine: Database, scorer: CurrentScorer, payment: NewPayment
    ) -> dict:
        """Save a payment, then score it. A scoring failure never loses it."""
        if payment.sender_id == payment.receiver_id:
            raise HTTPException(422, "Sender and receiver are the same account")
        if payment.paid_at > datetime.now(UTC) + timedelta(days=1):
            raise HTTPException(422, "The payment time is in the future")
        pair = {payment.sender_id, payment.receiver_id}
        if missing := pair - store.known_accounts(engine, pair):
            raise HTTPException(422, f"Unknown account: {', '.join(sorted(missing))}")
        added = store.save_payments(engine, pd.DataFrame([payment.model_dump()]))
        try:
            store.score_payments(engine, scorer, [payment.payment_id])
            scored = True
        except Exception:
            log.exception("Payment %s saved but not scored yet", payment.payment_id)
            scored = False
        return {"payment_id": payment.payment_id, "new": added == 1, "scored": scored}

    @app.post("/payments/{payment_id}/decisions", status_code=201)
    def decide(engine: Database, payment_id: str, decision: NewDecision) -> dict:
        note = decision.note.strip()
        if not store.add_decision(engine, payment_id, decision.decision, note):
            raise HTTPException(404, "No such payment")
        return {"payment_id": payment_id, "decision": decision.decision}


app = create_app()
