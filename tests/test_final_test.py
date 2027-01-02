from transactiq.final_test import final_results
from transactiq.model import fit
from transactiq.simulator import SimConfig, simulate
from transactiq.train import make_table


def test_only_the_last_days_are_measured():
    sim = simulate(SimConfig(seed=5, n_people=150, n_merchants=40, n_days=90))
    train = make_table(sim.payments, sim.accounts, sim.labels).days(15, 60)
    model = fit(train.clues, train.is_fraud, {"max_depth": 3}, rounds=30)

    totals, days, gain = final_results(model, sim.payments, sim.accounts, sim.labels)

    assert list(days.index) == list(range(76, 91))
    late = sim.payments["paid_at"] >= "2026-03-17T00:00+05:30"
    ids = set(sim.payments.loc[late, "payment_id"])
    frauds = sim.labels[sim.labels["payment_id"].isin(ids)]["is_fraud"].sum()
    assert days["fraud"].sum() == frauds > 0
    assert totals.loc["best possible", "pr_auc"] == 1
    assert gain[1] <= gain[0] <= gain[2]
