"""The Insights screen: what the analyst's decisions add up to."""

import altair as alt
import pandas as pd
import streamlit as st

from transactiq.dashboard import client
from transactiq.dashboard.words import local_time, rupees

BLUE = "#1f5fbf"
PERIODS = {7: "Last 7 days", 14: "Last 14 days", 28: "Last 28 days"}


def insights_page() -> None:
    st.title("Insights")
    days = st.selectbox(
        "Period", PERIODS, index=1, format_func=PERIODS.get, key="period", width=240
    )
    found = client.get("/insights", days=days)
    if not found:
        st.info("No payments yet. Load some with: python -m transactiq.load_data")
        return
    totals, before = found["totals"], found["totals_before"]
    if not totals["fraud"] + totals["safe"] + totals["not_sure"]:
        st.info(
            "No decisions in this period yet. Decide on some payments first, or add "
            "pretend ones with: python -m transactiq.demo"
        )
        return
    summary(totals, before, days)
    left, right = st.columns(2)
    by_day = pd.DataFrame(found["by_day"])
    by_day["Day"] = pd.to_datetime(by_day["day"]).dt.strftime("%d %b")
    with left.container(border=True, height="stretch"):
        st.subheader("Fraud found each day")
        bars(by_day, "Day", "fraud", "Fraud payments", ",.0f")
    with right.container(border=True, height="stretch"):
        st.subheader("Money in that fraud")
        bars(by_day, "Day", "fraud_amount", "Rupees", ",.0f")

    left, right = st.columns(2)
    with left.container(border=True, height="stretch"):
        st.subheader("Fraud by risk level")
        st.caption(
            "Share of decided payments that were fraud. Higher risk should mean more."
        )
        bars(pd.DataFrame(found["by_risk"]), "risk", "fraud_share", "Fraud", ".0%", 48)
    with right.container(border=True, height="stretch"):
        st.subheader("Who received it")
        receiver_types(found["by_receiver_type"])

    with st.container(border=True):
        st.subheader("Accounts that received fraud more than once")
        repeat_receivers(found["repeat_receivers"])
    with st.expander("Daily numbers as a table"):
        daily_table(by_day)


def share(totals: dict) -> float | None:
    decided = totals["fraud"] + totals["safe"]
    return totals["fraud"] / decided if decided else None


def summary(totals: dict, before: dict, days: int) -> None:
    fraud, money, right, left = st.columns(4)
    was_used = before["fraud"] + before["safe"] > 0

    def change(text: str) -> str | None:
        return text if was_used else None

    fraud.metric(
        "Fraud found",
        f"{totals['fraud']:,}",
        change(f"{totals['fraud'] - before['fraud']:+,}"),
        delta_color="off",
        help=f"Compared with the {days} days before.",
    )
    money.metric(
        "Money in that fraud",
        rupees(round(totals["fraud_amount"])),
        help="TransactIQ does not block payments, so this is money identified, "
        "not money saved.",
    )
    now, then = share(totals), share(before)
    right.metric(
        "Checks that were fraud",
        "-" if now is None else f"{now:.0%}",
        None if now is None or then is None else f"{(now - then) * 100:+.0f} points",
        delta_color="off",
        help="Out of payments marked Fraud or Safe.",
    )
    left.metric(
        "Still to check",
        f"{totals['unchecked']:,}",
        help="Payments in each day's top 100 with no decision.",
    )


def bars(
    table: pd.DataFrame, x: str, y: str, name: str, number: str, width: int = 0
) -> None:
    """One plain bar chart. One series, so one colour and no legend."""
    if table.empty:
        st.info("Nothing to show yet.")
        return
    chart = (
        alt.Chart(table)
        .mark_bar(color=BLUE, cornerRadiusEnd=4, **({"size": width} if width else {}))
        .encode(
            x=alt.X(x, sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y(
                y,
                title=None,
                axis=alt.Axis(format=number, tickCount=4, domain=False, ticks=False),
            ),
            tooltip=[
                alt.Tooltip(x, title=""),
                alt.Tooltip(y, title=name, format=number),
            ],
        )
        .properties(height=240)
    )
    st.altair_chart(chart)


def receiver_types(rows: list[dict]) -> None:
    st.dataframe(
        pd.DataFrame(
            {
                "Receiver": [row["category"].capitalize() for row in rows],
                "Decided": [row["decided"] for row in rows],
                "Fraud": [row["fraud"] for row in rows],
                "Money": [row["fraud_amount"] for row in rows],
            }
        ),
        hide_index=True,
        column_config={"Money": st.column_config.NumberColumn(format="₹%,.0f")},
    )


def repeat_receivers(rows: list[dict]) -> None:
    if not rows:
        st.info("None in this period.")
        return
    st.caption("They may be mule accounts. Check their other payments first.")
    st.dataframe(
        pd.DataFrame(
            {
                "Account": [row["receiver_id"] for row in rows],
                "Fraud payments": [row["fraud"] for row in rows],
                "Money": [row["fraud_amount"] for row in rows],
                "Different senders": [row["senders"] for row in rows],
                "Latest": local_time([row["last_fraud_at"] for row in rows]),
                "Still to check": [row["unchecked"] for row in rows],
            }
        ),
        hide_index=True,
        column_config={
            "Money": st.column_config.NumberColumn(format="₹%,.0f"),
            "Latest": st.column_config.DatetimeColumn(format="D MMM, h:mm a"),
        },
    )


def daily_table(by_day: pd.DataFrame) -> None:
    names = {
        "Day": "Day",
        "payments": "Payments",
        "checked": "Checked",
        "fraud": "Fraud",
        "fraud_amount": "Money in fraud",
        "unchecked": "Still to check",
    }
    st.dataframe(
        by_day[list(names)].rename(columns=names),
        hide_index=True,
        column_config={
            "Money in fraud": st.column_config.NumberColumn(format="₹%,.0f")
        },
    )
