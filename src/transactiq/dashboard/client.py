"""Talks to the API. The dashboard has no other source of data."""

import os

import httpx

# Shared, so each request reuses an open connection instead of starting a new one.
_http = httpx.Client(
    base_url=os.environ.get("API_URL", "http://127.0.0.1:8000"), timeout=30
)


class ApiError(Exception):
    """Something the analyst should see, in plain words."""


def call(method: str, path: str, **options):
    try:
        answer = _http.request(method, path, **options)
    except httpx.HTTPError as error:
        raise ApiError("The TransactIQ API is not reachable. Is it running?") from error
    if answer.is_error:
        raise ApiError(f"The API refused the request ({answer.status_code}).")
    return answer.json()


def get(path: str, **params):
    return call("GET", path, params=params)


def decide(payment_id: str, decision: str, note: str):
    body = {"decision": decision, "note": note}
    return call("POST", f"/payments/{payment_id}/decisions", json=body)
