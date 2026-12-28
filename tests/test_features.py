import pandas as pd
import pytest

from transactiq.features import BALANCE_FEATURES, BASE_FEATURES, build_features


@pytest.fixture
def transactions() -> pd.DataFrame:
    return pd.DataFrame(
        [
            # step, type, amount, nameDest, oldbalanceOrg
            (1, "TRANSFER", 100.0, "C1", 100.0),
            (2, "PAYMENT", 999.0, "C1", 5000.0),
            (3, "CASH_OUT", 50.0, "C1", 0.0),
            (3, "TRANSFER", 70.0, "C1", 500.0),
            (4, "TRANSFER", 10.0, "C1", 20.0),
        ],
        columns=["step", "type", "amount", "nameDest", "oldbalanceOrg"],
    ).assign(oldbalanceDest=0.0)


def test_only_scored_types_are_kept(transactions):
    result = build_features(transactions)

    assert result["type"].tolist() == ["TRANSFER", "CASH_OUT", "TRANSFER", "TRANSFER"]


def test_history_uses_earlier_steps_only(transactions):
    result = build_features(transactions)

    assert result["dest_prior_count"].tolist() == [0, 1, 1, 3]
    assert result["dest_prior_amount"].tolist() == [0.0, 100.0, 100.0, 220.0]
    assert result["is_new_dest"].tolist() == [1, 0, 0, 0]


def test_sender_balance_flags(transactions):
    result = build_features(transactions)

    assert result["sender_zero_balance"].tolist() == [0, 1, 0, 0]
    assert result["drains_sender"].tolist() == [1, 0, 0, 0]


def test_all_features_exist_and_input_is_unchanged(transactions):
    original = transactions.copy()

    result = build_features(transactions)

    assert set(BASE_FEATURES + BALANCE_FEATURES) <= set(result.columns)
    pd.testing.assert_frame_equal(transactions, original)
