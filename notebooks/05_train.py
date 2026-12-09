# Databricks notebook source
# MAGIC %md
# MAGIC Treina XGBoost (split temporal), loga no MLflow e registra uma nova versão no Unity Catalog.
# MAGIC Não promove: a promoção é decidida em 06_evaluate_promote.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import PurePosixPath

from databricks.sdk import WorkspaceClient

from finance_platform.audit import audited
from finance_platform.delta import monthly_spend
from finance_platform.evaluate import persist_metrics
from finance_platform.train import log_to_mlflow, train_model

with audited("train_model") as audit:
    # MLflow exige o diretório-pai do experimento no workspace
    WorkspaceClient().workspace.mkdirs(str(PurePosixPath(settings.experiment_path).parent))

    monthly = monthly_spend(spark, settings.table("transactions"))
    result = train_model(None, monthly=monthly)
    run_id, version = log_to_mlflow(result)
    persist_metrics(result.metrics, version, result.train_rows, result.valid_rows, settings, run_id=run_id)

    audit.records_processed = result.train_rows
    audit.model_version = version
    audit.extra = str({k: round(v, 4) for k, v in result.metrics.items()})

dbutils.jobs.taskValues.set("model_version", version)
display(spark.createDataFrame([{"model_version": version, "run_id": run_id, **result.metrics}]))
print(f"{settings.model_name} v{version} run={run_id} metrics={result.metrics}")
