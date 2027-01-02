"""Small builders shared by the tests."""


def new_payment(small_sim, **changes) -> dict:
    last = small_sim.payments.iloc[-1]
    return {
        "payment_id": "NEW1",
        "paid_at": last["paid_at"].isoformat(),
        "sender_id": last["sender_id"],
        "receiver_id": last["receiver_id"],
        "amount": 250.0,
        "device_id": last["device_id"],
    } | changes
