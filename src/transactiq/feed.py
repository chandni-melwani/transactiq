"""Live feed: sends payments to the running API one at a time, in time order.

It starts after the newest payment the app has, so it can be stopped and run again.
"""

import argparse
import os
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pandas as pd


def payments_after(payments: pd.DataFrame, latest: str | None) -> pd.DataFrame:
    """Payments still to send. The latest second is sent again in case it was cut."""
    payments = payments.sort_values("paid_at", kind="stable")
    if latest is None:
        return payments
    return payments[payments["paid_at"] >= pd.Timestamp(latest)]


def send(api: httpx.Client, payments: pd.DataFrame) -> Iterator[dict]:
    """Send each payment and give back what the API said about it."""
    for row in payments.to_dict("records"):
        row["paid_at"] = row["paid_at"].isoformat()
        answer = api.post("/payments", json=row)
        if answer.status_code == 422:  # refused, so sending it again cannot help
            yield {"payment_id": row["payment_id"], "new": False, "scored": False}
            continue
        answer.raise_for_status()
        yield answer.json()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Send simulated payments live")
    parser.add_argument("--data", type=Path, default=Path("data/simulated"))
    parser.add_argument("--per-second", type=float, default=2)
    parser.add_argument("--limit", type=int, help="stop after this many payments")
    args = parser.parse_args(argv)
    if not (args.data / "payments.csv").exists():
        parser.error(f"No data in {args.data}. Run: python -m transactiq.simulator")
    if args.per_second <= 0:
        parser.error("--per-second must be above 0")

    payments = pd.read_csv(args.data / "payments.csv", parse_dates=["paid_at"])
    url = os.environ.get("API_URL", "http://127.0.0.1:8000")
    sent = new = unscored = 0
    try:
        with httpx.Client(base_url=url, timeout=30) as api:
            latest = api.get("/status").raise_for_status().json()["latest_payment_at"]
            waiting = payments_after(payments, latest).head(args.limit)
            print(f"{len(waiting):,} payments to send. Press Ctrl+C to stop.")
            started = time.monotonic()
            for answer in send(api, waiting):
                sent += 1
                new += answer["new"]
                unscored += answer["new"] and not answer["scored"]
                if sent % 20 == 0:
                    print(f"Sent {sent:,}", flush=True)
                time.sleep(max(0, started + sent / args.per_second - time.monotonic()))
    except KeyboardInterrupt:
        print("Stopped. Run it again to carry on.")
    except httpx.HTTPError as error:
        parser.exit(1, f"Stopped after {sent:,}: the API failed. {error}\n")
    print(f"Sent {sent:,}: {new:,} new, {unscored:,} not scored yet")


if __name__ == "__main__":
    main()
