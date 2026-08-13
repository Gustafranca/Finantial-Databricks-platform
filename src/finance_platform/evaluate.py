"""Métricas de regressão e persistência em model_metrics."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from finance_platform.config import Settings, get_settings


def regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mae = float(np.mean(np.abs(y_true - y_pred)))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    ss_res = float(np.sum((y_true - y_pred) ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot else 0.0
    return {"mae": mae, "rmse": rmse, "r2": r2}


def persist_metrics(
    metrics: dict[str, float],
    model_version: str,
    train_rows: int,
    valid_rows: int,
    settings: Settings | None = None,
) -> pd.DataFrame:
    settings = settings or get_settings()
    row = pd.DataFrame(
        [
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "model_version": model_version,
                "mae": metrics["mae"],
                "rmse": metrics["rmse"],
                "r2": metrics["r2"],
                "train_rows": train_rows,
                "valid_rows": valid_rows,
            }
        ]
    )
    try:
        from pyspark.sql import SparkSession
    except ImportError:
        return row
    spark = SparkSession.builder.getOrCreate()
    spark.createDataFrame(row).write.mode("append").saveAsTable(settings.table("model_metrics"))
    return row
