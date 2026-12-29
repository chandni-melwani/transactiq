import pytest

from transactiq.metrics import precision_recall_at_k


def test_top_k_is_picked_per_day():
    day = [1, 1, 1, 2, 2, 2]
    is_fraud = [1, 0, 1, 0, 0, 1]
    score = [0.9, 0.8, 0.1, 0.3, 0.2, 0.1]

    precision, recall = precision_recall_at_k(day, is_fraud, score, k=2)

    assert precision == pytest.approx(0.25)  # day 1: 1 of 2, day 2: 0 of 2
    assert recall == pytest.approx(0.25)  # day 1: 1 of 2, day 2: 0 of 1
