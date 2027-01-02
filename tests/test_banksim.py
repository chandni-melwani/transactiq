"""Uses a small made-up file in BankSim's format, so no download is needed."""

import numpy as np
import pytest

from transactiq import banksim
from transactiq.train import make_table


@pytest.fixture(scope="module")
def file(tmp_path_factory):
    """Fraud is a large payment to one of two shops. Text is in single quotes."""
    rng = np.random.default_rng(0)
    lines = ["step,customer,age,gender,zipcodeOri,merchant,zipMerchant,category,"]
    lines[0] += "amount,fraud"
    for step in range(180):
        for _ in range(150):
            fraud = int(rng.random() < 0.02)
            customer, shop = rng.integers(60), rng.integers(2 if fraud else 12)
            amount = rng.gamma(2, 150 if fraud else 15)
            lines.append(
                f"{step},'C{customer}','2','M','28007','M{shop}','28007','es_food',"
                f"{amount:.2f},{fraud}"
            )
    lines.append("179,'C1','2','M','28007','M1','28007','es_food',0,0")
    path = tmp_path_factory.mktemp("banksim") / "small.csv"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_the_file_is_read_into_our_shape(file):
    payments, accounts, labels = banksim.read_banksim(file)

    assert len(payments) == len(labels) == 180 * 150  # the payment of 0 is left out
    assert payments["sender_id"].str.match(r"^C\d+$").all()  # quotes are gone
    assert set(accounts["kind"]) == {"person", "merchant"}
    assert set(payments["receiver_id"]) <= set(accounts["account_id"])


def test_the_whole_comparison_runs(file):
    table = make_table(*banksim.read_banksim(file), last_day=banksim.LAST_DAY)
    totals, gain, _ = banksim.compare(table)

    assert table.labels["day"].max() == 180
    assert totals.loc["best possible", "pr_auc"] == 1
    assert totals.loc["XGBoost model", "pr_auc"] > totals.loc["random order", "pr_auc"]
    assert gain[1] <= gain[0] <= gain[2]


def test_a_missing_file_gives_a_clear_message(tmp_path, capsys):
    with pytest.raises(SystemExit):
        banksim.main(["--file", str(tmp_path / "none.csv")])
    assert "is missing" in capsys.readouterr().err
