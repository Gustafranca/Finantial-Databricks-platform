"""Treino XGBoost + registro MLflow. Split temporal obrigatório."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBRegressor

from finance_platform.config import get_settings
from finance_platform.evaluate import regression_metrics
from finance_platform.features import (
    aggregate_monthly,
    features_from_monthly,
    model_matrix,
    temporal_split,
)

NUMERIC_FEATURES = [
    "month",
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
    run_id: str | None = None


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
    transactions: pd.DataFrame | None,
    validation_months: int = 3,
    seed: int = 42,
    monthly: pd.DataFrame | None = None,
) -> TrainResult:
    """Treina com split temporal. Aceita transações brutas ou agregados mensais."""
    if monthly is None:
        if transactions is None:
            raise ValueError("informe transactions ou monthly")
        monthly = aggregate_monthly(transactions)
    features = features_from_monthly(monthly)
    train_df, valid_df = temporal_split(features, validation_months=validation_months)
    X_train, y_train = model_matrix(train_df)
    X_valid, y_valid = model_matrix(valid_df)
    if X_train.empty or X_valid.empty:
        raise ValueError("features insuficientes após dropna — gere mais histórico")

    pipeline = build_pipeline(seed=seed)
    pipeline.fit(X_train, y_train)
    preds = pipeline.predict(X_valid)
    metrics = regression_metrics(y_valid.to_numpy(), np.asarray(preds))
    # baseline ingênuo: "o próximo mês gasta o mesmo que o anterior"
    baseline = regression_metrics(
        y_valid.to_numpy(), X_valid["previous_month_spending"].to_numpy(dtype=float)
    )
    metrics["baseline_mae"] = baseline["mae"]
    return TrainResult(
        metrics=metrics,
        model=pipeline,
        feature_names=NUMERIC_FEATURES + CATEGORICAL_FEATURES,
        train_rows=len(X_train),
        valid_rows=len(X_valid),
    )


def log_to_mlflow(result: TrainResult, code_version: str = "0.2.0") -> tuple[str, str]:
    """Registra no MLflow + Unity Catalog. Retorna (run_id, versão UC registrada)."""
    import mlflow
    from mlflow.models import infer_signature

    settings = get_settings()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_experiment(settings.experiment_path)
    with mlflow.start_run() as run:
        model_params = result.model.named_steps["model"].get_params()
        mlflow.log_params(
            {
                "model": type(result.model.named_steps["model"]).__name__,
                **{
                    k: model_params[k]
                    for k in ("n_estimators", "max_depth", "learning_rate", "subsample", "colsample_bytree")
                },
                "validation_months": 3,
                "code_version": code_version,
                "features": ",".join(result.feature_names),
            }
        )
        mlflow.log_metrics(result.metrics)
        mlflow.log_metrics({"train_rows": result.train_rows, "valid_rows": result.valid_rows})
        example = pd.DataFrame(
            {
                "month": [1],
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
        info = mlflow.sklearn.log_model(
            result.model,
            artifact_path="model",
            registered_model_name=settings.model_name,
            signature=signature,
            serialization_format="cloudpickle",
        )
        version = getattr(info, "registered_model_version", None)
        if version is None:
            client = mlflow.MlflowClient(registry_uri="databricks-uc")
            found = client.search_model_versions(f"run_id='{run.info.run_id}'")
            version = max(int(v.version) for v in found) if found else None
        if version is None:
            raise RuntimeError("modelo logado mas sem versão registrada no Unity Catalog")
        return run.info.run_id, str(version)


@dataclass
class PromotionDecision:
    promote: bool
    reason: str


def promotion_decision(
    candidate_mae: float,
    baseline_mae: float,
    production_mae: float | None,
    tolerance: float = 0.02,
) -> PromotionDecision:
    """Promove só se o candidato bate o baseline ingênuo e não piora o modelo em produção."""
    if not np.isfinite(candidate_mae):
        return PromotionDecision(False, "MAE do candidato inválido")
    if candidate_mae >= baseline_mae:
        return PromotionDecision(
            False, f"MAE {candidate_mae:,.2f} não bate o baseline ingênuo {baseline_mae:,.2f}"
        )
    if production_mae is not None and candidate_mae > production_mae * (1 + tolerance):
        return PromotionDecision(
            False, f"MAE {candidate_mae:,.2f} pior que produção {production_mae:,.2f}"
        )
    return PromotionDecision(True, "bate baseline e produção")


def current_alias_version(model_name: str, alias: str = "production") -> str | None:
    from mlflow import MlflowClient

    client = MlflowClient(registry_uri="databricks-uc")
    try:
        return str(client.get_model_version_by_alias(model_name, alias).version)
    except Exception as exc:  # alias ainda não existe
        if "RESOURCE_DOES_NOT_EXIST" in str(exc) or "not found" in str(exc).lower():
            return None
        raise


def set_alias(model_name: str, version: str, alias: str = "production") -> None:
    from mlflow import MlflowClient

    MlflowClient(registry_uri="databricks-uc").set_registered_model_alias(model_name, alias, version)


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
        result.run_id, result.model_version = log_to_mlflow(result)
    print(json.dumps(result.metrics, indent=2))
    return result


if __name__ == "__main__":
    main()
