# Databricks notebook source
# MAGIC %md
# MAGIC Treina XGBoost, loga no MLflow Databricks e registra no Unity Catalog.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import PurePosixPath

from databricks.sdk import WorkspaceClient

from finance_platform.audit import build_audit, persist_audit
from finance_platform.evaluate import persist_metrics
from finance_platform.train import log_to_mlflow, train_model

# MLflow exige o diretório-pai do experimento no workspace
WorkspaceClient().workspace.mkdirs(str(PurePosixPath(settings.experiment_path).parent))

tx = spark.table(settings.table("transactions")).toPandas()
result = train_model(tx)
run_id = log_to_mlflow(result)
persist_metrics(result.metrics, run_id, result.train_rows, result.valid_rows, settings)

display(
    spark.createDataFrame(
        [
            {
                "run_id": run_id,
                "mae": result.metrics["mae"],
                "rmse": result.metrics["rmse"],
                "r2": result.metrics["r2"],
                "train_rows": result.train_rows,
                "valid_rows": result.valid_rows,
            }
        ]
    )
)

persist_audit(
    build_audit(
        "finance-monthly",
        "train_model",
        "SUCCESS",
        records_processed=result.train_rows,
        model_version=run_id,
        extra=str(result.metrics),
    )
)
print(f"mlflow_run={run_id} model={settings.model_name}")
