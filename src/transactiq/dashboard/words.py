"""How the screens write money and time."""

import pandas as pd


def rupees(amount: float) -> str:
    return f"₹{amount:,.2f}".removesuffix(".00")


def local_time(values) -> pd.Series:
    times = pd.to_datetime(pd.Series(values), utc=True, format="ISO8601")
    return times.dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)


def when(value: str) -> str:
    return local_time([value])[0].strftime("%d %b %Y, %I:%M %p")
