from datetime import date

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset
from finance_platform.predict import predict_next_month
from finance_platform.train import train_model


def _history() -> pd.DataFrame:
    data = generate_dataset(date(2024, 1, 1), date(2026, 1, 1), rows_per_month=180, seed=21)
    return pd.concat(data.values(), ignore_index=True)


@pytest.mark.unit
def test_xgboost_trains_and_predicts():
    tx = _history()
    result = train_model(tx, validation_months=3, seed=21)
    assert set(result.metrics) == {"mae", "rmse", "r2", "baseline_mae"}
    assert result.train_rows > 0
    assert result.valid_rows > 0
    assert result.metrics["mae"] > 0
    preds = predict_next_month(result.model, tx, model_version="test-v1")
    assert not preds.empty
    assert (preds["predicted_amount"] >= 0).all()
    assert preds["model_version"].eq("test-v1").all()
    assert preds["target_month"].nunique() == 1
    assert set(preds.columns) >= {
        "prediction_date",
        "target_month",
        "department",
        "category",
        "predicted_amount",
        "model_version",
        "generated_at",
    }


@pytest.mark.unit
def test_model_beats_naive_baseline_on_synthetic_history():
    result = train_model(_history(), validation_months=3, seed=21)
    assert result.metrics["mae"] < result.metrics["baseline_mae"]


@pytest.mark.unit
@pytest.mark.parametrize(
    "candidate, baseline, production, expected",
    [
        (90.0, 100.0, None, True),     # sem produção: basta bater o baseline
        (110.0, 100.0, None, False),   # pior que o baseline ingênuo
        (90.0, 100.0, 80.0, False),    # pior que o modelo em produção
        (81.0, 100.0, 80.0, True),     # dentro da tolerância de 2%
    ],
)
def test_promotion_decision(candidate, baseline, production, expected):
    from finance_platform.train import promotion_decision

    assert promotion_decision(candidate, baseline, production).promote is expected
