"""Passos do pipeline mensal. Cada task do Workflow chama um --step."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

import pandas as pd

from finance_platform.audit import build_audit, persist_audit
from finance_platform.config import get_settings
from finance_platform.evaluate import persist_metrics
from finance_platform.features import build_monthly_features
from finance_platform.generate import generate_dataset, write_monthly_csvs
from finance_platform.ingest import ingest_directory, load_existing_state, persist_on_databricks
from finance_platform.insights import compute_monthly_facts, facts_to_bullets
from finance_platform.predict import predict_next_month
from finance_platform.train import log_to_mlflow, train_model


def load_transactions(settings) -> pd.DataFrame:
    try:
        from pyspark.sql import SparkSession

        spark = SparkSession.builder.getOrCreate()
        if spark.catalog.tableExists(settings.table("transactions")):
            return spark.table(settings.table("transactions")).toPandas()
    except Exception:
        pass
    local = Path("data/local/transactions.parquet")
    if local.exists():
        return pd.read_parquet(local)
    raise RuntimeError("tabela/arquivo de transações não encontrado")


def load_predictions(settings) -> pd.DataFrame:
    try:
        from pyspark.sql import SparkSession

        spark = SparkSession.builder.getOrCreate()
        if spark.catalog.tableExists(settings.table("predictions")):
            return spark.table(settings.table("predictions")).toPandas()
    except Exception:
        pass
    local = Path("data/local/predictions.parquet")
    return pd.read_parquet(local) if local.exists() else pd.DataFrame()


def write_table_or_local(frame: pd.DataFrame, table_name: str, local_name: str, persist: bool) -> None:
    settings = get_settings()
    if persist:
        from pyspark.sql import SparkSession

        spark = SparkSession.builder.getOrCreate()
        spark.createDataFrame(frame).write.mode("append").saveAsTable(settings.table(table_name))
        return
    Path("data/local").mkdir(parents=True, exist_ok=True)
    frame.to_parquet(f"data/local/{local_name}", index=False)


def step_generate(output: str) -> None:
    dataset = generate_dataset(date(2024, 1, 1), date(2026, 7, 1))
    paths = write_monthly_csvs(dataset, Path(output))
    persist_audit(build_audit("finance-monthly", "generate_csv", "SUCCESS", records_processed=len(paths)))


def step_ingest(input_dir: str, persist: bool) -> None:
    settings = get_settings()
    ids, fps = load_existing_state(settings) if persist else (set(), set())
    inserted, errors, reports = ingest_directory(Path(input_dir), ids, fps)
    if persist:
        persist_on_databricks(inserted, errors, reports, settings)
    elif not inserted.empty:
        Path("data/local").mkdir(parents=True, exist_ok=True)
        inserted.to_parquet("data/local/transactions.parquet", index=False)
    persist_audit(
        build_audit(
            "finance-monthly",
            "ingest_csv",
            "SUCCESS",
            records_processed=sum(r.records_inserted for r in reports),
        )
    )


def step_features(persist: bool) -> None:
    settings = get_settings()
    features = build_monthly_features(load_transactions(settings))
    Path("data/local").mkdir(parents=True, exist_ok=True)
    features.to_parquet("data/local/features.parquet", index=False)
    persist_audit(
        build_audit("finance-monthly", "feature_engineering", "SUCCESS", records_processed=len(features))
    )
    print(f"feature_rows={len(features)}")


def step_train(persist: bool) -> None:
    settings = get_settings()
    result = train_model(load_transactions(settings))
    if persist:
        result.run_id, result.model_version = log_to_mlflow(result)
    else:
        result.model_version = "local-unregistered"
    persist_metrics(
        result.metrics,
        result.model_version,
        result.train_rows,
        result.valid_rows,
        settings,
        run_id=result.run_id,
        persist=persist,
    )
    Path("data/local").mkdir(parents=True, exist_ok=True)
    Path("data/local/last_run.json").write_text(
        json.dumps({"model_version": result.model_version, "metrics": result.metrics})
    )
    persist_audit(
        build_audit(
            "finance-monthly",
            "train_model",
            "SUCCESS",
            records_processed=result.train_rows,
            model_version=result.model_version,
        )
    )
    print(json.dumps({"model_version": result.model_version, **result.metrics}))


def step_evaluate() -> None:
    path = Path("data/local/last_run.json")
    payload = json.loads(path.read_text()) if path.exists() else {"metrics": {}}
    persist_audit(
        build_audit(
            "finance-monthly",
            "evaluate_model",
            "SUCCESS",
            model_version=payload.get("model_version"),
            extra=json.dumps(payload.get("metrics", {})),
        )
    )
    print(json.dumps(payload))


def step_register() -> None:
    path = Path("data/local/last_run.json")
    payload = json.loads(path.read_text()) if path.exists() else {}
    persist_audit(
        build_audit(
            "finance-monthly",
            "register_model",
            "SUCCESS",
            model_version=payload.get("model_version", "local-unregistered"),
        )
    )


def step_predict(persist: bool) -> None:
    settings = get_settings()
    tx = load_transactions(settings)
    result = train_model(tx)
    version = "local-unregistered"
    local_meta = Path("data/local/last_run.json")
    if local_meta.exists():
        version = json.loads(local_meta.read_text()).get("model_version", version)
    preds = predict_next_month(result.model, tx, model_version=version)
    write_table_or_local(preds, "predictions", "predictions.parquet", persist)
    persist_audit(
        build_audit(
            "finance-monthly",
            "generate_predictions",
            "SUCCESS",
            records_processed=len(preds),
            model_version=version,
        )
    )


def step_insights(persist: bool) -> None:
    settings = get_settings()
    tx = load_transactions(settings)
    preds = load_predictions(settings)
    facts = compute_monthly_facts(tx, preds)
    version = "unknown"
    local_meta = Path("data/local/last_run.json")
    if local_meta.exists():
        version = json.loads(local_meta.read_text()).get("model_version", version)
    insights = pd.DataFrame(
        [
            {
                "insight_month": facts.get("current_month"),
                "facts_json": json.dumps(facts),
                "bullets": " | ".join(facts_to_bullets(facts)),
                "generated_at": facts.get("generated_at"),
                "model_version": version,
            }
        ]
    )
    write_table_or_local(insights, "monthly_insights", "insights.parquet", persist)
    persist_audit(
        build_audit("finance-monthly", "update_ai_insights", "SUCCESS", model_version=version)
    )
    print(insights["bullets"].iloc[0])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--step",
        required=True,
        choices=[
            "generate",
            "ingest",
            "features",
            "train",
            "evaluate",
            "register",
            "predict",
            "insights",
        ],
    )
    parser.add_argument("--input", default=None)
    parser.add_argument("--output", default=None)
    parser.add_argument("--persist", action="store_true")
    args = parser.parse_args(argv)
    settings = get_settings()

    if args.step == "generate":
        step_generate(args.output or settings.volume_path)
    elif args.step == "ingest":
        step_ingest(args.input or settings.volume_path, args.persist)
    elif args.step == "features":
        step_features(args.persist)
    elif args.step == "train":
        step_train(args.persist)
    elif args.step == "evaluate":
        step_evaluate()
    elif args.step == "register":
        step_register()
    elif args.step == "predict":
        step_predict(args.persist)
    else:
        step_insights(args.persist)


if __name__ == "__main__":
    main()
