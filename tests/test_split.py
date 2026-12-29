import pandas as pd

from transactiq.split import split_by_day


def test_split_boundaries():
    df = pd.DataFrame({"step": [1, 360, 361, 480, 481, 743]})

    train, validation, test = split_by_day(df)

    assert train["step"].tolist() == [1, 360]
    assert validation["step"].tolist() == [361, 480]
    assert test["step"].tolist() == [481, 743]
