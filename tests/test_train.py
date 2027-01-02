import json

import numpy as np
import pytest

from transactiq import train
from transactiq.simulator import SimConfig, simulate
from transactiq.split import day_number


@pytest.fixture(scope="module")
def small_sim():
    return simulate(SimConfig(seed=5, n_people=150, n_merchants=40, n_days=80))


def test_the_final_test_days_cannot_change_the_model(small_sim):
    payments, accounts = small_sim.payments, small_sim.accounts
    late = payments.loc[day_number(payments["paid_at"]) > 75, "payment_id"]
    labels = small_sim.labels.copy()
    labels.loc[labels["payment_id"].isin(late), "is_fraud"] = 1
    changed = payments.copy()
    is_late = changed["payment_id"].isin(late)
    changed.loc[is_late, "amount"] = 99_999
    assert is_late.sum() > 100

    real, _ = train.train_model(train.make_table(payments, accounts, small_sim.labels))
    other, _ = train.train_model(train.make_table(changed, accounts, labels))

    assert real.name == other.name


def test_training_saves_a_model_with_its_results(small_sim, tmp_path, capsys):
    for name in ("payments", "accounts", "labels"):
        getattr(small_sim, name).to_csv(tmp_path / f"{name}.csv", index=False)

    train.main(["--data", str(tmp_path), "--out", str(tmp_path), "--other-seeds"])

    about = json.loads((tmp_path / "about.json").read_text(encoding="utf-8"))
    results = about["validation"]
    assert results["best possible"]["pr_auc"] == 1
    assert results["XGBoost model"]["pr_auc"] > results["random order"]["pr_auc"]
    assert "scam type is hidden" in capsys.readouterr().out


def test_hiding_a_scam_removes_only_that_scam(small_sim):
    table = train.make_table(small_sim.payments, small_sim.accounts, small_sim.labels)
    hidden = table.without("testing")

    before, after = table.labels["scam_type"], hidden.labels["scam_type"]
    assert "testing" not in set(after)
    assert len(before) - len(after) == np.sum(before == "testing") > 0
