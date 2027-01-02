"""The analyst's screens. Run: streamlit run src/transactiq/dashboard/app.py"""

import os
from html import escape

import pandas as pd
import streamlit as st

from transactiq.dashboard import client
from transactiq.dashboard.follow_page import follow_page
from transactiq.dashboard.insights_page import insights_page
from transactiq.dashboard.words import local_time, rupees, when

DONE_SHOWN = 500  # the API sends at most this many
DECISIONS = {"fraud": "Fraud", "safe": "Safe", "not_sure": "Not sure"}


def online_demo() -> bool:
    """Online, strangers share one copy, so they get no way to write to each other."""
    return os.environ.get("ONLINE_DEMO") == "1"


def open_payment(payment_id: str | None) -> None:
    st.session_state.payment_id = payment_id
    # A new key clears the row that was clicked in the table.
    st.session_state.table_version = st.session_state.get("table_version", 0) + 1


# --- queue ----------------------------------------------------------------


def queue_page() -> None:
    st.title("Payments to review")
    days = [row["day"] for row in client.get("/days")]
    if not days:
        st.info("No payments yet. Load some with: python -m transactiq.load_data")
        return
    day = st.selectbox(
        "Day",
        days,
        key="day",
        format_func=lambda d: pd.Timestamp(d).strftime("%a %d %b %Y"),
        width=240,
    )
    to_check = client.get("/queue/to-check", day=day)
    check_again = client.get("/queue/check-again")
    done = client.get("/queue/done")
    first, second, third = st.tabs(
        [
            f"To check ({len(to_check)})",
            f"Check again ({len(check_again)})",
            f"Done ({len(done)}{'+' if len(done) == DONE_SHOWN else ''})",
        ]
    )
    with first:
        st.caption("The day's 100 riskiest payments. Tick a row to open it.")
        payment_table(to_check, "to_check", "Nothing left to check for this day.")
    with second:
        st.caption("Payments marked Not sure, from every day. They stay until decided.")
        payment_table(check_again, "check_again", "Nothing is waiting.")
    with third:
        st.caption("Every decided payment, newest first. Open one to change it.")
        payment_table(done, "done", "No decisions yet.")


def payment_table(rows: list[dict], name: str, empty: str) -> None:
    if not rows:
        st.info(empty)
        return
    table = pd.DataFrame(
        {
            "Risk": [row["score"] for row in rows],
            "Amount": [row["amount"] for row in rows],
            "Time": local_time([row["paid_at"] for row in rows]),
            "Paid to": [row["receiver_category"].capitalize() for row in rows],
            "Main reason": [main_reason(row) for row in rows],
        }
    )
    if name in ("check_again", "done"):
        table["Decision"] = [DECISIONS[row["decision"]] for row in rows]
        table["Note"] = [row["note"] for row in rows]
    key = f"{name}-{st.session_state.get('table_version', 0)}"

    def open_chosen() -> None:
        """Runs before the page is drawn again, so the payment opens at once."""
        chosen = st.session_state[key].selection.rows
        if chosen:
            open_payment(rows[chosen[0]]["payment_id"])

    st.dataframe(
        table,
        key=key,
        hide_index=True,
        on_select=open_chosen,
        selection_mode="single-row",
        height=560 if len(rows) > 14 else "auto",
        column_config={
            "Risk": st.column_config.ProgressColumn(
                format="%.0f", min_value=0, max_value=100, width="small"
            ),
            "Amount": st.column_config.NumberColumn(format="₹%,.0f", width="small"),
            "Time": st.column_config.DatetimeColumn(format="D MMM, h:mm a"),
            "Main reason": st.column_config.TextColumn(width="large"),
        },
    )


def main_reason(row: dict) -> str:
    reasons = (row["reasons"] or {}).get("for") or []
    return " · ".join(reasons[:2]) or "No strong reason"


# --- payment details ------------------------------------------------------


def details_page(payment_id: str) -> None:
    st.button("← Back to the list", on_click=open_payment, args=[None])
    scroll_to_top(payment_id)
    payment = client.get(f"/payments/{payment_id}")
    st.title(f"{rupees(payment['amount'])} on {when(payment['paid_at'])}")
    st.caption(f"Payment {payment['payment_id']} · Phone {payment['device_id']}")

    risk, sender, receiver = st.columns(3)
    score = payment["score"]
    risk.metric("Risk", "Not scored yet" if score is None else f"{score:.0f} / 100")
    account_box(sender, "From", payment["sender"])
    account_box(receiver, "To", payment["receiver"])

    reasons = payment["reasons"] or {"for": [], "against": []}
    risky, calm = st.columns(2)
    reason_list(risky, "Why it looks risky", reasons["for"], "No strong reason found.")
    reason_list(calm, "Why it may be fine", reasons["against"], "Nothing reassuring.")

    decision_form(payment)
    histories(payment)


def scroll_to_top(payment_id: str) -> None:
    """Show each newly opened payment from the top, so none is decided unread.

    Streamlit has no setting for this. The ID makes the script run once a payment.
    """
    script = "document.querySelector('[data-testid=stMain]')?.scrollTo(0, 0)"
    st.html(
        f"<script data-payment='{escape(payment_id)}'>{script}</script>",
        unsafe_allow_javascript=True,
    )


def account_box(column, label: str, account: dict) -> None:
    opened = pd.Timestamp(account["opened_on"]).strftime("%d %b %Y")
    column.metric(label, account["account_id"])
    column.caption(f"{account['category'].capitalize()} · opened {opened}")


def reason_list(column, title: str, reasons: list[str], empty: str) -> None:
    with column.container(border=True, height="stretch"):
        st.subheader(title)
        for reason in reasons:
            st.markdown(f"- {reason}")
        if not reasons:
            st.caption(empty)


def decision_form(payment: dict) -> None:
    past = payment["decisions"]
    with st.container(border=True):
        st.subheader("Your decision")
        if past:
            st.write(f"Current decision: **{DECISIONS[past[0]['decision']]}**")
        if online_demo():
            st.caption("Notes are switched off in the online demo.")
        else:
            st.text_area(
                "Note (optional)",
                max_chars=1_000,
                key=f"note-{payment['payment_id']}",
                placeholder="What did you check?",
            )
        buttons = st.columns(3)
        for column, (decision, label) in zip(buttons, DECISIONS.items(), strict=True):
            column.button(
                label,
                key=f"decide-{decision}",
                on_click=save_decision,
                args=[payment["payment_id"], decision],
                type="primary" if decision == "fraud" else "secondary",
                width="stretch",
            )
        st.caption("TransactIQ never blocks a payment. Saving opens the next one.")
        if past:
            st.write("Decision history")
            st.dataframe(
                pd.DataFrame(
                    {
                        "When": local_time([row["decided_at"] for row in past]),
                        "Decision": [DECISIONS[row["decision"]] for row in past],
                        "Note": [row["note"] for row in past],
                    }
                ),
                hide_index=True,
            )


def save_decision(payment_id: str, decision: str) -> None:
    """Save, then open the next payment so the analyst keeps moving.

    The note is read here, because the click can arrive together with new text.
    """
    note = st.session_state.get(f"note-{payment_id}", "")
    try:
        client.decide(payment_id, decision, note)
        queue = next_payments()
    except client.ApiError as error:
        st.session_state.message = f"Not saved. {error}"
        return
    st.session_state.message = f"Saved as {DECISIONS[decision]}."
    open_payment(queue[0]["payment_id"] if queue else None)


def next_payments() -> list[dict]:
    """The list the analyst came from."""
    if st.session_state.get("page") == "Follow the money":
        return client.get("/follow-up")["payments"]
    day = st.session_state.get("chosen_day")
    return client.get("/queue/to-check", day=day) if day else []


def histories(payment: dict) -> None:
    sender, receiver, related = st.tabs(
        [
            "Sender's earlier payments",
            "Receiver's earlier payments",
            f"Related risky payments ({len(payment['related'])})",
        ]
    )
    with sender:
        history_table(payment["sender_history"])
    with receiver:
        history_table(payment["receiver_history"])
    with related:
        st.caption("High-risk payments within a week that share an account or phone.")
        for row in payment["related"]:
            decided = DECISIONS.get(row["decision"], "Not decided")
            st.button(
                f"{rupees(row['amount'])} · {when(row['paid_at'])} · "
                f"risk {row['score']:.0f} · {decided}",
                key=f"related-{row['payment_id']}",
                on_click=open_payment,
                args=[row["payment_id"]],
            )
        if not payment["related"]:
            st.info("None found.")


def history_table(rows: list[dict]) -> None:
    if not rows:
        st.info("No earlier payments.")
        return
    st.dataframe(
        pd.DataFrame(
            {
                "Time": local_time([row["paid_at"] for row in rows]),
                "Direction": [row["direction"].capitalize() for row in rows],
                "Amount": [row["amount"] for row in rows],
                "Other account": [row["other_account"] for row in rows],
                "Phone": [row["device_id"] for row in rows],
            }
        ),
        hide_index=True,
        column_config={
            "Amount": st.column_config.NumberColumn(format="₹%,.0f"),
            "Time": st.column_config.DatetimeColumn(format="D MMM, h:mm a"),
        },
    )


# --- the app --------------------------------------------------------------


def leave_payment() -> None:
    open_payment(None)


@st.fragment(run_every="5s")
def live_status() -> None:
    """Counts that keep themselves up to date.

    New payments are announced, not pushed into the list, so that rows do not move
    while the analyst is reading them.
    """
    try:
        status = client.get("/status")
    except client.ApiError:
        st.caption("Not connected to the API.")
        return
    if st.session_state.payments_seen is None:
        st.session_state.payments_seen = status["payments"]
    st.metric("Payments", f"{status['payments']:,}")
    st.metric("Not scored yet", f"{status['not_scored']:,}")
    arrived = status["payments"] - st.session_state.payments_seen
    if arrived > 0 and st.button(f"Show {arrived:,} new", key="show_new"):
        st.rerun()


def main() -> None:
    st.set_page_config("TransactIQ", page_icon="🔎", layout="wide")
    with st.sidebar:
        st.header("TransactIQ")
        st.radio(
            "Page",
            ["Review", "Follow the money", "Insights"],
            key="page",
            on_change=leave_payment,
        )
        st.session_state.payments_seen = None
        live_status()
        st.caption("Runs on UPI-style simulated data, not real UPI data.")
        if online_demo():
            st.caption(
                "Online demo: decisions are shared by all visitors and are cleared "
                "when it restarts."
            )
    try:
        if message := st.session_state.pop("message", None):
            st.toast(message, duration="long")  # seen wherever the page is scrolled
        if payment_id := st.session_state.get("payment_id"):
            details_page(payment_id)
        elif st.session_state.page == "Follow the money":
            follow_page(payment_table)
        elif st.session_state.page == "Insights":
            insights_page()
        else:
            # Streamlit forgets a hidden widget's value, so keep the day ourselves.
            if "chosen_day" in st.session_state:
                st.session_state.setdefault("day", st.session_state.chosen_day)
            queue_page()
            st.session_state.chosen_day = st.session_state.get("day")
    except client.ApiError as error:
        st.error(str(error))


main()
