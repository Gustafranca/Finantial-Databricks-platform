# Databricks notebook source
# MAGIC %md
# MAGIC Feature engineering temporal. A soma mensal é feita no Spark; o pandas só recebe
# MAGIC ~48 séries × N meses. Calendário completo: mês sem gasto entra como 0.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import audited
from finance_platform.delta import monthly_spend
from finance_platform.features import features_from_monthly

with audited("feature_engineering") as audit:
    monthly = monthly_spend(spark, settings.table("transactions"))
    if monthly.empty:
        raise RuntimeError("transactions vazia")
    features = features_from_monthly(monthly)
    features_table = settings.table("monthly_features")
    # tabela derivada e reconstruída a cada execução: overwrite completo é intencional
    spark.createDataFrame(features).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(
        features_table
    )
    audit.records_processed = len(features)

display(spark.table(features_table).orderBy("month_start", "department", "category").limit(20))
print(f"feature_rows={len(features)} table={features_table}")
