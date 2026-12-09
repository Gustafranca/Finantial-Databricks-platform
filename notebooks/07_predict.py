# Databricks notebook source
# MAGIC %md
# MAGIC Carrega o modelo de produção (alias) e grava a previsão do próximo mês.
# MAGIC `predictions` guarda o histórico: só as linhas do mesmo mês-alvo são substituídas,
# MAGIC o que permite comparar previsto × realizado nos meses seguintes.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

import mlflow

from finance_platform.audit import audited
from finance_platform.delta import monthly_spend, replace_where
from finance_platform.predict import predict_next_month
from finance_platform.train import current_alias_version

with audited("generate_predictions") as audit:
    version = current_alias_version(settings.model_name, settings.model_alias)
    if version is None:
        raise RuntimeError(f"{settings.model_name} não tem alias {settings.model_alias}")
    mlflow.set_registry_uri("databricks-uc")
    # carrega a versão exata para registrar qual modelo gerou cada previsão
    model = mlflow.pyfunc.load_model(f"models:/{settings.model_name}/{version}")

    monthly = monthly_spend(spark, settings.table("transactions"))
    preds = predict_next_month(model, None, model_version=version, monthly=monthly)
    pred_table = settings.table("predictions")
    replace_where(spark, preds, pred_table, "target_month")

    audit.records_processed = len(preds)
    audit.model_version = version
    audit.extra = f"target_month={preds['target_month'].iloc[0]}"

display(spark.sql(f"SELECT target_month, count(*) series, round(sum(predicted_amount), 2) total FROM {pred_table} GROUP BY ALL ORDER BY 1"))
print(f"predictions={len(preds)} target={preds['target_month'].iloc[0]} model=v{version}")
