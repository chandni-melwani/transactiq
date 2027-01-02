"""Runs the whole app inside one process, for a free online demo.

Free hosts run one program and keep nothing when it stops. So each start builds a small
world from scratch: a private PostgreSQL, simulated payments, a model and the API. The
dashboard then works as usual. Visitors can reach only the dashboard.
"""

import logging
import os
import secrets
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import pandas as pd
import uvicorn
from sqlalchemy import URL

from transactiq import demo, feed, store
from transactiq.api import create_app
from transactiq.database import connect
from transactiq.simulator import SimConfig, simulate
from transactiq.split import VALIDATION_DAYS
from transactiq.train import make_table, train_model

log = logging.getLogger(__name__)
PEOPLE = 500  # a quarter of the full size, to start sooner and need less memory
LIVE_HOURS = 6  # the last part of the newest day arrives while people watch


def postgres_programs() -> Path | None:
    """Where PostgreSQL's programs are. Debian keeps them out of the normal path."""
    if found := shutil.which("initdb"):
        return Path(found).parent
    versions = Path("/usr/lib/postgresql").glob("*/bin/initdb")
    newest = max(versions, key=lambda path: int(path.parts[-3]), default=None)
    return newest.parent if newest else None


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def start_postgres(folder: Path) -> tuple[URL, Path]:
    """A new, empty database that only this computer can reach."""
    programs = postgres_programs()
    if programs is None:
        raise RuntimeError("PostgreSQL is not installed. See packages.txt")
    data, password_file = folder / "db", folder / "password"
    password, port = secrets.token_hex(16), free_port()
    password_file.touch(mode=0o600)
    password_file.write_text(password)
    subprocess.run(
        [programs / "initdb", "-D", data, "-U", "transactiq", "-E", "UTF8"]
        + ["--locale=C", "--auth=scram-sha-256", f"--pwfile={password_file}"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    password_file.unlink()
    # The data is thrown away at the end, so waiting for the disk is not worth it.
    options = f"-p {port} -c listen_addresses=127.0.0.1 -c fsync=off "
    options += f"-c unix_socket_directories={folder}"
    subprocess.run(
        [programs / "pg_ctl", "-D", data, "-l", folder / "db.log", "-o", options]
        + ["-w", "start"],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    url = URL.create(
        "postgresql+psycopg", "transactiq", password, "127.0.0.1", port, "postgres"
    )
    return url, data


def start_api(engine, scorer) -> tuple[uvicorn.Server, str]:
    port = free_port()
    app = create_app(engine, scorer, retry_seconds=30)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server, f"http://127.0.0.1:{port}"
        time.sleep(0.1)
    raise RuntimeError("The API did not start")


def send_slowly(url: str, payments: pd.DataFrame, seconds: float) -> None:
    try:
        with httpx.Client(base_url=url, timeout=30) as api:
            for _ in feed.send(api, payments):
                time.sleep(seconds)
    except httpx.HTTPError:
        log.exception("The live payments stopped")


@dataclass
class Demo:
    data: Path
    engine: object
    server: uvicorn.Server
    feed: threading.Thread

    def stop(self) -> None:
        self.server.should_exit = True
        self.engine.dispose()
        subprocess.run(
            [postgres_programs() / "pg_ctl", "-D", self.data, "-m", "immediate"]
            + ["stop"],
            check=True,
            stdout=subprocess.DEVNULL,
        )


def start(
    folder: Path, people: int = PEOPLE, seconds_between_payments: float = 15
) -> Demo:
    """Build everything, then point the dashboard at it."""
    world = simulate(SimConfig(n_people=people, n_merchants=max(30, people // 9)))
    table = make_table(world.payments, world.accounts, world.labels)
    model, _ = train_model(table)

    url, data = start_postgres(folder)
    engine = connect(url)
    first_day = world.payments["paid_at"].min().normalize()
    end = first_day + pd.Timedelta(days=VALIDATION_DAYS)
    now = end - pd.Timedelta(hours=LIVE_HOURS)
    paid_at = world.payments["paid_at"]
    store.save_accounts(engine, world.accounts)
    store.save_payments(engine, world.payments[paid_at < now])
    store.score_everything(engine, model)
    fraud = world.labels["is_fraud"] == 1
    fraud_ids = set(world.labels.loc[fraud, "payment_id"])
    demo.decide_past_days(engine, fraud_ids, n_days=28)

    server, address = start_api(engine, model)
    os.environ["API_URL"] = address
    os.environ["ONLINE_DEMO"] = "1"
    coming = world.payments[(paid_at >= now) & (paid_at < end)].sort_values("paid_at")
    live = threading.Thread(
        target=send_slowly,
        args=[address, coming[store.PAYMENT_COLUMNS], seconds_between_payments],
        daemon=True,
    )
    live.start()
    return Demo(data, engine, server, live)
