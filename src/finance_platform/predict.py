"""Gera previsões do próximo mês por departamento + categoria."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from finance_platform.features import (
    INFERENCE_COLUMNS,
    MODEL_INPUT_COLUMNS,
    aggregate_monthly,
    inference_features,
    next_month_start,
)

PREDICTION_COLUMNS = [
    "prediction_date",
    "target_month",
    "department",
    "category",
    "predicted_amount",
    "model_version",
    "generated_at",
]


def predict_next_month(
    model,
    transactions: pd.DataFrame | None,
    model_version: str,
    monthly: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Prevê o mês seguinte ao último mês observado.

    Aceita transações brutas ou agregados mensais já calculados (ex.: GROUP BY no Spark).
    As features vêm de `inference_features`, o mesmo código usado no treino.
    """
    if monthly is None:
        if transactions is None:
            raise ValueError("informe transactions ou monthly")
        monthly = aggregate_monthly(transactions)
    inference = inference_features(monthly)
    columns = INFERENCE_COLUMNS if _is_pyfunc(model) else MODEL_INPUT_COLUMNS
    predicted = model.predict(inference[columns])
    now = datetime.now(timezone.utc)
    return pd.DataFrame(
        {
            "prediction_date": pd.Timestamp(now.date()),
            "target_month": inference["month_start"].dt.strftime("%Y-%m"),
            "department": inference["department"].values,
            "category": inference["category"].values,
            # gasto não pode ser negativo; a regressão às vezes extrapola abaixo de zero
            "predicted_amount": pd.Series(predicted).clip(lower=0).round(2).values,
            "model_version": str(model_version),
            "generated_at": pd.Timestamp(now).tz_localize(None),
        }
    )[PREDICTION_COLUMNS]


def _is_pyfunc(model) -> bool:
    return type(model).__module__.startswith("mlflow")


__all__ = ["PREDICTION_COLUMNS", "next_month_start", "predict_next_month"]
