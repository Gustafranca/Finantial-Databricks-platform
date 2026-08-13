# Databricks notebook source
# MAGIC %md
# MAGIC Carrega o modelo UC @production e grava predictions. Não re-treina.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import build_audit, persist_audit
from finance_platform.predict import predict_next_month
from finance_platform.train import load_production_model

tx = spark.table(settings.table("transactions")).toPandas()
model = load_production_model(settings.model_name, settings.model_alias)
preds = predict_next_month(model, tx, model_version=f"{settings.model_name}@{settings.model_alias}")

pred_table = settings.table("predictions")
spark.createDataFrame(preds).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(pred_table)
display(spark.table(pred_table))

persist_audit(
    build_audit(
        "finance-monthly",
        "generate_predictions",
        "SUCCESS",
        records_processed=len(preds),
        model_version=f"{settings.model_name}@{settings.model_alias}",
    )
)
print(f"predictions={len(preds)} table={pred_table}")
