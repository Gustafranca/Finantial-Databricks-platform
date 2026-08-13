"""Treino XGBoost + registro MLflow. Split temporal obrigatório."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from finance_platform.config import get_settings
from finance_platform.evaluate import regression_metrics
from finance_platform.features import build_monthly_features, model_matrix, temporal_split

NUMERIC_FEATURES = [
    "year",
    "month",
    "quarter",
    "previous_month_spending",
    "previous_year_spending",
    "rolling_average_3",
    "rolling_average_6",
    "historical_spending",
]
CATEGORICAL_FEATURES = ["department", "category"]


@dataclass
class TrainResult:
    metrics: dict[str, float]
    model: Pipeline
    feature_names: list[str]
    train_rows: int
    valid_rows: int
    model_version: str | None = None


def build_pipeline(seed: int = 42) -> Pipeline:
    preprocess = ColumnTransformer(
        transformers=[
            ("num", "passthrough", NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ]
    )
    model = XGBRegressor(
        n_estimators=300,
        max_depth=5,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        objective="reg:squarederror",
        random_state=seed,
        n_jobs=4,
    )
    return Pipeline([("prep", preprocess), ("model", model)])


def train_model(
    transactions: pd.DataFrame,
    validation_months: int = 3,
    seed: int = 42,
) -> TrainResult:
    features = build_monthly_features(transactions)
    train_df, valid_df = temporal_split(features, validation_months=validation_months)
    X_train, y_train = model_matrix(train_df)
    X_valid, y_valid = model_matrix(valid_df)
    if X_train.empty or X_valid.empty:
        raise ValueError("features insuficientes após dropna — gere mais histórico")

    pipeline = build_pipeline(seed=seed)
    pipeline.fit(X_train, y_train)
    preds = pipeline.predict(X_valid)
    metrics = regression_metrics(y_valid.to_numpy(), np.asarray(preds))
    return TrainResult(
        metrics=metrics,
        model=pipeline,
        feature_names=NUMERIC_FEATURES + CATEGORICAL_FEATURES,
        train_rows=len(X_train),
        valid_rows=len(X_valid),
    )


def log_to_mlflow(result: TrainResult, code_version: str = "0.1.0") -> str:
    """Registra no MLflow Databricks + Unity Catalog. Falha se o registry não estiver disponível."""
    import mlflow
    from mlflow.models import infer_signature

    settings = get_settings()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(settings.experiment_path)
    with mlflow.start_run() as run:
        mlflow.log_params(
            {
                "model": "XGBRegressor",
                "n_estimators": 300,
                "max_depth": 5,
                "learning_rate": 0.08,
                "validation_months": 3,
                "code_version": code_version,
                "features": ",".join(result.feature_names),
            }
        )
        mlflow.log_metrics(result.metrics)
        mlflow.log_metrics({"train_rows": result.train_rows, "valid_rows": result.valid_rows})
        example = pd.DataFrame(
            {
                "year": [2026],
                "month": [1],
                "quarter": [1],
                "previous_month_spending": [1000.0],
                "previous_year_spending": [900.0],
                "rolling_average_3": [950.0],
                "rolling_average_6": [940.0],
                "historical_spending": [930.0],
                "department": ["TI"],
                "category": ["Software"],
            }
        )
        signature = infer_signature(example, result.model.predict(example))
        mlflow.sklearn.log_model(
            result.model,
            artifact_path="model",
            registered_model_name=settings.model_name,
            signature=signature,
            serialization_format="cloudpickle",
            skops_trusted_types=[
                "xgboost.core.Booster",
                "xgboost.sklearn.XGBRegressor",
            ],
        )
        return run.info.run_id


def set_production_alias(model_name: str | None = None, alias: str = "production") -> str:
    from mlflow import MlflowClient

    settings = get_settings()
    name = model_name or settings.model_name
    client = MlflowClient(registry_uri="databricks-uc")
    versions = client.search_model_versions(f"name='{name}'")
    if not versions:
        raise RuntimeError(f"nenhuma versão registrada para {name}")
    latest = max(versions, key=lambda v: int(v.version))
    client.set_registered_model_alias(name, alias, latest.version)
    return str(latest.version)


def load_production_model(model_name: str | None = None, alias: str = "production"):
    import mlflow

    mlflow.set_registry_uri("databricks-uc")
    settings = get_settings()
    name = model_name or settings.model_name
    return mlflow.pyfunc.load_model(f"models:/{name}@{alias}")


def main(argv: list[str] | None = None) -> TrainResult:
    parser = argparse.ArgumentParser(description="Treina XGBoost de despesas mensais.")
    parser.add_argument("--input", required=True, help="CSV ou parquet de transações")
    parser.add_argument("--model-out", default="data/local/model.json")
    parser.add_argument("--metrics-out", default="data/local/metrics.json")
    parser.add_argument("--log-mlflow", action="store_true")
    args = parser.parse_args(argv)

    path = Path(args.input)
    transactions = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
    result = train_model(transactions)
    Path(args.metrics_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.metrics_out).write_text(json.dumps(result.metrics, indent=2))
    if args.log_mlflow:
        result.model_version = log_to_mlflow(result)
    print(json.dumps(result.metrics, indent=2))
    return result


if __name__ == "__main__":
    main()
