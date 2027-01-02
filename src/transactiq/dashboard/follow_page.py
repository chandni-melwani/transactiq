"""The Follow the money screen: payments linked to fraud already found."""

from collections import defaultdict

import streamlit as st

from transactiq.dashboard import client
from transactiq.dashboard.words import rupees

ARROWS_SHOWN = 15
SHOWN = 100  # the API sends at most this many


def follow_page(payment_table) -> None:
    st.title("Follow the money")
    found = client.get("/follow-up")
    accounts = {row["account_id"]: row for row in found["accounts"]}
    if not accounts:
        st.info(
            "Nothing to follow yet. When you mark a payment to a person as Fraud, "
            "payments linked to it appear here."
        )
        return
    count = len(found["payments"])
    st.subheader(f"Check these next ({count}{'+' if count == SHOWN else ''})")
    st.caption(
        "Not decided yet, and linked to fraud found in the last two weeks. Most will "
        "still be innocent. Tick a row to open it."
    )
    rows = [row | {"reasons": {"for": [row["why"]]}} for row in found["payments"]]
    payment_table(rows, "follow", "Every linked payment has been decided.")

    with st.container(border=True):
        st.subheader("How the money moved")
        chosen = st.selectbox(
            "Account that received fraud",
            accounts,
            format_func=lambda name: (
                f"{name} · {accounts[name]['fraud']} fraud · "
                f"{rupees(accounts[name]['amount'])}"
            ),
            width=400,
        )
        flows = [
            row
            for row in found["flows"]
            if chosen in (row["sender_id"], row["receiver_id"])
        ]
        st.caption("Solid red: marked as fraud. Dashed grey: linked, not decided yet.")
        st.graphviz_chart(money_map(flows, chosen), width="content")


def money_map(flows: list[dict], chosen: str) -> str:
    """A drawing in the DOT language. Payments between the same two are added up."""
    arrows = defaultdict(list)
    for row in flows:
        arrows[row["sender_id"], row["receiver_id"], row["kind"]].append(row["amount"])
    largest = sorted(arrows.items(), key=lambda item: (item[0][2], -sum(item[1])))
    lines = [
        "digraph { rankdir=LR; bgcolor=transparent;",
        'node [shape=box, style="rounded,filled", fillcolor="#f3f6fa", '
        'color="#7f8a99", fontname="sans-serif", fontsize=11];',
        'edge [fontname="sans-serif", fontsize=10];',
        f'"{chosen}" [fillcolor="#1f5fbf", color="#1f5fbf", fontcolor=white];',
    ]
    for (sender, receiver, kind), amounts in largest[:ARROWS_SHOWN]:
        label = rupees(sum(amounts))
        if len(amounts) > 1:
            label += f" in {len(amounts)}"
        look = 'color="#b3261e", penwidth=2' if kind == "fraud" else "style=dashed"
        lines.append(f'"{sender}" -> "{receiver}" [label="{label}", {look}];')
    return "\n".join([*lines, "}"])
