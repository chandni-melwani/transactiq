"""The online demo. Starting it needs PostgreSQL's own programs, which CI has."""

import os

import httpx
import pytest

from tests.test_dashboard import api, first, open_app  # noqa: F401
from transactiq import online


def test_visitors_cannot_leave_notes_for_each_other(api, first, monkeypatch):  # noqa: F811
    monkeypatch.setenv("ONLINE_DEMO", "1")

    app = open_app(payment_id=first["payment_id"])

    assert not app.text_area
    assert any("shared by all visitors" in text.value for text in app.caption)
    app.button(key="decide-safe").click().run()
    assert not app.exception
    done = api.get("/queue/done").json()
    assert [row["payment_id"] for row in done] == [first["payment_id"]]


@pytest.mark.skipif(not online.postgres_programs(), reason="PostgreSQL not installed")
def test_it_starts_from_nothing(tmp_path, monkeypatch):
    for name in ("API_URL", "ONLINE_DEMO"):
        monkeypatch.setenv(name, "")  # so both are put back afterwards

    demo = online.start(tmp_path, people=300, seconds_between_payments=0.01)
    try:
        status = httpx.get(f"{os.environ['API_URL']}/status").json()
        assert status["payments"] > 1_000
        assert status["scorer"].startswith("model-")
        demo.feed.join(timeout=60)
        later = httpx.get(f"{os.environ['API_URL']}/status").json()
        assert later["payments"] > status["payments"]
        assert later["not_scored"] == 0
        page = httpx.get(f"{os.environ['API_URL']}/insights", timeout=30).json()
        assert page["totals"]["fraud"] > 0  # pretend past decisions
    finally:
        demo.stop()
