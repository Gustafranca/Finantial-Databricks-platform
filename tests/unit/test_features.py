from datetime import date

import pandas as pd
import pytest

from finance_platform.features import (
    add_lag_features,
    build_monthly_features,
    features_from_monthly,
    inference_features,
    temporal_split,
)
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


def _monthly(months_amounts: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "month_start": pd.to_datetime(list(months_amounts)),
            "department": "TI",
            "category": "Software",
            "amount": list(months_amounts.values()),
        }
    )


@pytest.mark.unit
def test_missing_month_counts_as_zero_not_as_previous_row():
    # março sem gasto: o "mês anterior" de abril é março (0), não fevereiro
    monthly = _monthly({"2025-01-01": 100.0, "2025-02-01": 200.0, "2025-04-01": 400.0})
    feats = features_from_monthly(monthly).set_index("month_start")
    assert len(feats) == 4
    assert feats.loc["2025-03-01", "amount"] == 0.0
    assert feats.loc["2025-04-01", "previous_month_spending"] == 0.0


@pytest.mark.unit
def test_inference_features_match_training_features_for_same_month():
    # as features do mês-alvo têm de ser as que o treino calcularia para aquele mês
    history = {f"2024-{m:02d}-01": float(100 * m) for m in range(1, 13)}
    history.update({f"2025-{m:02d}-01": float(1000 + 10 * m) for m in range(1, 7)})
    full = _monthly(history)
    train_view = features_from_monthly(full).set_index("month_start").loc["2025-06-01"]
    upto_may = full.loc[full["month_start"] < "2025-06-01"]
    infer = inference_features(upto_may).iloc[0]
    assert infer["month_start"] == pd.Timestamp("2025-06-01")
    for col in (
        "previous_month_spending",
        "previous_year_spending",
        "rolling_average_3",
        "rolling_average_6",
        "historical_spending",
    ):
        assert infer[col] == pytest.approx(train_view[col]), col
