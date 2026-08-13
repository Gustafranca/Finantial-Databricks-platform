"""Gera previsões do próximo mês por departamento + categoria."""

from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
from pandas.tseries.offsets import MonthBegin

from finance_platform.features import build_monthly_features


def next_month_start(features: pd.DataFrame) -> pd.Timestamp:
    last = pd.to_datetime(features["month_start"]).max()
    return (last + MonthBegin(1)).normalize()


def build_inference_frame(features: pd.DataFrame) -> pd.DataFrame:
    """Usa o último mês observado de cada série para montar features do mês seguinte."""
    latest = (
        features.sort_values("month_start")
        .groupby(["department", "category"], as_index=False)
        .tail(1)
        .copy()
    )
    target = next_month_start(features)
    latest["month_start"] = target
    latest["year"] = target.year
    latest["month"] = target.month
    latest["quarter"] = (target.month - 1) // 3 + 1
    latest["previous_month_spending"] = latest["amount"]
    latest["previous_year_spending"] = latest["previous_year_spending"].fillna(
        latest["historical_spending"]
    )
    latest["rolling_average_3"] = latest["rolling_average_3"].fillna(latest["amount"])
    latest["rolling_average_6"] = latest["rolling_average_6"].fillna(latest["amount"])
    latest["historical_spending"] = latest["historical_spending"].fillna(latest["amount"])
    return latest


def predict_next_month(model, transactions: pd.DataFrame, model_version: str) -> pd.DataFrame:
    features = build_monthly_features(transactions)
    inference = build_inference_frame(features)
    X = inference[
        [
            "year",
            "month",
            "quarter",
            "previous_month_spending",
            "previous_year_spending",
            "rolling_average_3",
            "rolling_average_6",
            "historical_spending",
            "department",
            "category",
        ]
    ]
    predicted = model.predict(X)
    now = datetime.now(timezone.utc)
    return pd.DataFrame(
        {
            "prediction_date": now.date().isoformat(),
            "target_month": inference["month_start"].dt.strftime("%Y-%m"),
            "department": inference["department"].values,
            "category": inference["category"].values,
            "predicted_amount": predicted.round(2),
            "model_version": model_version,
            "generated_at": now.isoformat(),
        }
    )
