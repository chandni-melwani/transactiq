import json

import numpy as np
import pandas as pd
import pytest

from transactiq.clues import CLUES
from transactiq.evaluate import measure, per_day, recall_gain_range
from transactiq.model import ModelScorer, fit
from transactiq.reasons import explain
from transactiq.scoring import RuleScorer, get_scorer
from transactiq.simulator import SimConfig, simulate
from transactiq.split import day_number
from transactiq.train import make_table


@pytest.fixture(scope="module")
def table():
    sim = simulate(SimConfig(seed=3, n_people=300, n_merchants=40, n_days=40))
    return make_table(sim.payments, sim.accounts, sim.labels, last_day=35)


@pytest.fixture(scope="module")
def model(table):
    return fit(table.clues, table.is_fraud, {"max_depth": 3}, rounds=40)


def test_later_days_never_reach_training(table):
    assert table.labels["day"].min() == 15
    assert table.labels["day"].max() == 35


def test_clues_and_answers_stay_on_the_same_row():
    sim = simulate(SimConfig(seed=3, n_people=100, n_merchants=40, n_days=20))
    shuffled = sim.labels.sample(frac=1, random_state=0)

    table = make_table(sim.payments, sim.accounts, shuffled, last_day=20)

    truth = sim.labels.set_index("payment_id")["is_fraud"]
    found = table.labels.set_index("payment_id")["is_fraud"]
    pd.testing.assert_series_equal(found, truth.loc[found.index])
    amounts = sim.payments.loc[table.clues.index, "amount"]
    assert (table.clues["amount"] == amounts).all()


def test_answers_are_not_among_the_clues(table):
    assert list(table.clues.columns) == CLUES
    assert not {"is_fraud", "scam_type", "story", "day"} & set(CLUES)
    assert not [clue for clue in CLUES if clue.endswith("_id")]


def test_days_are_counted_from_indian_midnight():
    times = ["2026-01-01 00:00", "2026-01-01 23:59", "2026-01-02 00:00"]
    paid_at = pd.Series(pd.to_datetime(times).tz_localize("Asia/Kolkata"))

    assert day_number(paid_at).tolist() == [1, 1, 2]
    assert day_number(paid_at.dt.tz_convert("UTC")).tolist() == [1, 1, 2]


def test_risk_is_0_to_100_and_keeps_the_models_order(model, table):
    risk, margin = model.score(table.clues), model.margin(table.clues)

    assert risk.between(0, 100).all()
    assert (np.diff(risk.to_numpy()[np.argsort(margin)]) >= 0).all()


def test_about_the_top_2_percent_get_a_risk_of_50(model, table):
    assert (model.score(table.clues) >= 50).mean() == pytest.approx(0.025, abs=0.01)


def test_reasons_add_up_to_the_models_output(model, table):
    some = table.clues.iloc[:200]
    parts = model.parts(some).sum(axis=1)
    left_over = model.margin(some) - parts

    assert left_over.std() < 1e-3  # only the fixed starting point remains


def test_risky_payments_get_reasons(model, table):
    top = table.clues.loc[model.score(table.clues).nlargest(20).index]
    parts = model.parts(top).to_dict("records")
    clues = top.to_dict("records")

    explained = [explain(c, p)["for"] for c, p in zip(clues, parts, strict=True)]
    assert sum(len(reasons) > 0 for reasons in explained) >= 18


def test_a_saved_model_scores_the_same_after_loading(model, table, tmp_path):
    model.save(tmp_path, {})
    loaded = get_scorer(tmp_path)

    assert loaded.name == model.name
    pd.testing.assert_series_equal(loaded.score(table.clues), model.score(table.clues))


def test_a_model_trained_on_other_clues_is_refused(model, tmp_path):
    model.save(tmp_path, {})
    about = json.loads((tmp_path / "about.json").read_text(encoding="utf-8"))
    about["clues"] = about["clues"][1:]
    (tmp_path / "about.json").write_text(json.dumps(about), encoding="utf-8")

    with pytest.raises(ValueError, match="Train it again"):
        ModelScorer.load(tmp_path)


def test_rules_are_used_when_there_is_no_model(tmp_path):
    assert isinstance(get_scorer(tmp_path), RuleScorer)


@pytest.fixture
def two_days():
    return pd.DataFrame(
        {
            "day": [1, 1, 1, 2, 2, 2],
            "is_fraud": [1, 0, 1, 0, 0, 1],
            "scam_type": ["testing", "none", "mule_account", "none", "none", "testing"],
        }
    )


def test_measure_counts_fraud_in_each_days_top(two_days):
    result = measure([9, 8, 1, 3, 2, 1], two_days, k=1)

    assert result["recall"] == pytest.approx(1 / 3)
    assert result["precision"] == pytest.approx(1 / 2)
    assert result["testing"] == pytest.approx(1 / 2)
    assert result["mule_account"] == 0
    assert np.isnan(result["tricked_victim"])


def test_daily_counts_and_the_gain_between_two_scores(two_days):
    good, bad = [9, 1, 8, 1, 2, 9], [1, 9, 2, 9, 2, 1]

    assert per_day(good, two_days, k=1)["caught"].tolist() == [1, 1]
    assert recall_gain_range(good, good, two_days, k=1) == (0, 0, 0)
    assert recall_gain_range(good, bad, two_days, k=1)[0] == pytest.approx(2 / 3)
