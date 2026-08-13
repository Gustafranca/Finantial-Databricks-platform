# Databricks notebook source
# MAGIC %md
# MAGIC Lê model_metrics gravado no treino. Sem arquivo local.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import build_audit, persist_audit

metrics_table = settings.table("model_metrics")
latest = spark.sql(
    f"SELECT * FROM {metrics_table} ORDER BY generated_at DESC LIMIT 1"
)
if latest.count() == 0:
    raise RuntimeError("model_metrics vazia — o treino não persistiu métricas")

row = latest.collect()[0]
display(latest)
persist_audit(
    build_audit(
        "finance-monthly",
        "evaluate_model",
        "SUCCESS",
        model_version=row.model_version,
        extra=f"mae={row.mae} rmse={row.rmse} r2={row.r2}",
    )
)
print(f"model_version={row.model_version} mae={row.mae} r2={row.r2}")
