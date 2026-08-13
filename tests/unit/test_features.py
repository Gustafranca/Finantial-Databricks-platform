from datetime import date

import pandas as pd
import pytest

from finance_platform.features import add_lag_features, build_monthly_features, temporal_split
from finance_platform.generate import generate_dataset


def _tx() -> pd.DataFrame:
    data = generate_dataset(date(2024, 1, 1), date(2025, 6, 1), rows_per_month=80, seed=11)
    return pd.concat(data.values(), ignore_index=True)


@pytest.mark.unit
def test_lags_do_not_use_future_values():
    monthly = pd.DataFrame(
        {
            "month_start": pd.to_datetime(["2024-01-01", "2024-02-01", "2024-03-01"]),
            "department": ["TI"] * 3,
            "category": ["Software"] * 3,
            "amount": [100.0, 200.0, 400.0],
        }
    )
    featured = add_lag_features(monthly)
    assert pd.isna(featured.loc[0, "previous_month_spending"])
    assert featured.loc[1, "previous_month_spending"] == 100.0
    assert featured.loc[2, "previous_month_spending"] == 200.0
    assert featured.loc[2, "rolling_average_3"] == pytest.approx(150.0)


@pytest.mark.unit
def test_temporal_split_keeps_order():
    features = build_monthly_features(_tx())
    train, valid = temporal_split(features, validation_months=3)
    assert train["month_start"].max() < valid["month_start"].min()
    assert valid["month_start"].nunique() == 3


@pytest.mark.unit
def test_temporal_split_rejects_short_history():
    short = pd.DataFrame(
        {
            "month_start": pd.to_datetime(["2024-01-01", "2024-02-01"]),
            "amount": [1, 2],
        }
    )
    with pytest.raises(ValueError):
        temporal_split(short, validation_months=3)
