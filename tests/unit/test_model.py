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
    assert set(result.metrics) == {"mae", "rmse", "r2"}
    assert result.train_rows > 0
    assert result.valid_rows > 0
    assert result.metrics["mae"] > 0
    preds = predict_next_month(result.model, tx, model_version="test-v1")
    assert not preds.empty
    assert (preds["predicted_amount"] > 0).all()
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
