import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from transactiq.simulator import SimConfig, simulate
from transactiq.simulator.config import (
    HIGH_LIMIT,
    HIGH_LIMIT_CATEGORIES,
    LOOKALIKE_STORIES,
    NEW_PHONE_LIMIT,
    PAYMENT_LIMIT,
    SCAM_TYPES,
)
from transactiq.simulator.generate import main

SMALL = SimConfig(seed=11, n_people=400, n_merchants=80, n_days=45)


@pytest.fixture(scope="module")
def sim():
    return simulate(SMALL)


@pytest.fixture(scope="module")
def labelled(sim):
    return sim.payments.merge(sim.labels, on="payment_id", validate="one_to_one")


def test_same_seed_gives_same_data(sim):
    again = simulate(SMALL)

    pd.testing.assert_frame_equal(sim.payments, again.payments)
    pd.testing.assert_frame_equal(sim.accounts, again.accounts)
    pd.testing.assert_frame_equal(sim.labels, again.labels)


def test_different_seed_gives_different_data(sim):
    other = simulate(SimConfig(seed=12, n_people=400, n_merchants=80, n_days=45))

    assert not sim.payments.equals(other.payments)


def test_labels_are_kept_out_of_payments(sim):
    assert list(sim.payments.columns) == [
        "payment_id",
        "paid_at",
        "sender_id",
        "receiver_id",
        "amount",
        "device_id",
    ]
    assert list(sim.accounts.columns) == ["account_id", "kind", "category", "opened_on"]
    assert list(sim.labels.columns) == ["payment_id", "is_fraud", "scam_type", "story"]
    assert set(sim.payments["payment_id"]) == set(sim.labels["payment_id"])


def test_values_are_valid(sim):
    payments, accounts = sim.payments, sim.accounts

    assert not payments.isna().any().any()
    assert payments["payment_id"].is_unique
    assert accounts["account_id"].is_unique
    assert (payments["amount"] >= 1).all()
    assert (payments["amount"] == payments["amount"].round(2)).all()
    assert (payments["sender_id"] != payments["receiver_id"]).all()
    known = set(accounts["account_id"])
    assert set(payments["sender_id"]) | set(payments["receiver_id"]) <= known


def test_payment_limits_hold(sim):
    category = sim.payments["receiver_id"].map(
        sim.accounts.set_index("account_id")["category"]
    )
    high = category.isin(HIGH_LIMIT_CATEGORIES)

    assert sim.payments.loc[~high, "amount"].max() <= PAYMENT_LIMIT
    assert sim.payments.loc[high, "amount"].max() <= HIGH_LIMIT


def test_payments_are_in_time_order_and_inside_the_period(sim):
    paid_at = sim.payments["paid_at"]
    start = pd.Timestamp(SMALL.start, tz="Asia/Kolkata")

    assert paid_at.is_monotonic_increasing
    assert paid_at.min() >= start
    assert paid_at.max() < start + pd.Timedelta(days=SMALL.n_days)


def test_no_payment_before_an_account_opens(sim):
    opened = sim.accounts.set_index("account_id")["opened_on"]
    paid_on = sim.payments["paid_at"].dt.tz_localize(None).dt.normalize()

    for side in ("sender_id", "receiver_id"):
        assert (paid_on >= sim.payments[side].map(opened)).all()


def test_new_phone_limit_holds_for_24_hours(sim):
    checked = 0
    by_sender = dict(list(sim.payments.groupby("sender_id")))
    for row in sim.registrations.itertuples():
        sent = by_sender.get(row.account_id)
        if sent is None:
            continue
        end = row.registered_at + pd.Timedelta(hours=24)
        window = sent[(sent["paid_at"] >= row.registered_at) & (sent["paid_at"] < end)]
        assert window["amount"].sum() <= NEW_PHONE_LIMIT
        checked += len(window)
    assert checked > 0


def test_average_amounts_are_near_published_upi_figures(sim):
    kind = sim.accounts.set_index("account_id")["kind"]
    to_shop = sim.payments["receiver_id"].map(kind) == "merchant"
    amount = sim.payments["amount"]

    assert 900 < amount.mean() < 1_700  # published: about 1,240 to 1,310
    assert 400 < amount[to_shop].mean() < 900  # published: about 590 to 640
    assert 0.55 < to_shop.mean() < 0.72  # published: about 0.64


def test_fraud_is_rare(sim):
    assert 0.001 < sim.labels["is_fraud"].mean() < 0.005


def test_every_scam_and_every_lookalike_is_present(sim):
    labels = sim.labels
    fraud = labels[labels["is_fraud"] == 1]
    innocent = labels[labels["is_fraud"] == 0]

    assert set(fraud["scam_type"]) == set(SCAM_TYPES)
    assert set(innocent["scam_type"]) == {"none"}
    assert set(LOOKALIKE_STORIES) <= set(innocent["story"])
    assert innocent["story"].isin(LOOKALIKE_STORIES).sum() > len(fraud)


def test_testing_scam_is_a_tiny_payment_then_a_larger_one(labelled):
    testing = labelled[labelled["scam_type"] == "testing"]

    first = testing.groupby("sender_id")["amount"].first()
    largest = testing.groupby("sender_id")["amount"].max()
    assert (first < 50).all()
    assert (largest > 50).mean() > 0.8  # a few are cut off or declined


def test_mules_only_pass_on_after_receiving_scam_money(labelled):
    fraud = labelled[labelled["is_fraud"] == 1]
    first_received = (
        fraud[fraud["scam_type"] != "mule_account"]
        .groupby("receiver_id")["paid_at"]
        .min()
    )
    passed_on = fraud[fraud["scam_type"] == "mule_account"]

    assert (passed_on["paid_at"] > passed_on["sender_id"].map(first_received)).all()


def test_scam_receivers_also_get_innocent_payments(labelled):
    scam_receivers = set(labelled.loc[labelled["is_fraud"] == 1, "receiver_id"])
    innocent_receivers = set(labelled.loc[labelled["is_fraud"] == 0, "receiver_id"])

    shared = len(scam_receivers & innocent_receivers) / len(scam_receivers)
    assert shared > 0.9


def test_fake_shop_scams_go_to_a_few_dishonest_shops(labelled):
    """Paying a genuine, popular shop must not be labelled as a fake-shop scam."""
    fake = labelled[labelled["story"] == "fake_shop"]

    assert len(fake) > 0
    assert fake["receiver_id"].nunique() <= 3


def test_ids_order_and_clock_do_not_reveal_fraud(labelled):
    same_second = labelled.groupby("paid_at").cumcount()
    giveaways = {
        "payment_id": labelled["payment_id"].str[1:].astype(int),
        "second": labelled["paid_at"].dt.second,
        "minute": labelled["paid_at"].dt.minute,
        "order within a second": same_second,
    }
    for name, values in giveaways.items():
        auc = roc_auc_score(labelled["is_fraud"], values)
        assert 0.4 < auc < 0.6, name


def test_smallest_size_works_when_there_are_few_shops():
    """This seed once crashed: it had too few shops to pick dishonest ones from."""
    tiny = simulate(SimConfig(seed=227, n_people=50, n_merchants=30, n_days=14))

    assert set(SCAM_TYPES) == set(tiny.labels["scam_type"]) - {"none"}


def test_sizes_that_are_too_small_are_refused():
    with pytest.raises(ValueError, match="at least"):
        SimConfig(n_people=10)


def test_command_writes_three_files(tmp_path, capsys):
    main(
        ["--out", str(tmp_path), "--people", "60", "--merchants", "40", "--days", "20"]
    )

    names = sorted(path.name for path in tmp_path.iterdir())
    assert names == ["accounts.csv", "labels.csv", "payments.csv"]
    header = (tmp_path / "payments.csv").read_text(encoding="utf-8").splitlines()[0]
    assert "fraud" not in header
    assert "UPI-style simulated data" in capsys.readouterr().out
