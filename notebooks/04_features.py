# Databricks notebook source
# MAGIC %md
# MAGIC Feature engineering temporal a partir de Delta. Materializa monthly_features.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import build_audit, persist_audit
from finance_platform.features import build_monthly_features

tx = spark.table(settings.table("transactions")).toPandas()
if tx.empty:
    raise RuntimeError("transactions vazia")

features = build_monthly_features(tx)
features_spark = spark.createDataFrame(features)
features_table = settings.table("monthly_features")
features_spark.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(features_table)

display(spark.table(features_table).orderBy("month_start", "department", "category").limit(20))
persist_audit(build_audit("finance-monthly", "feature_engineering", "SUCCESS", records_processed=len(features)))
print(f"feature_rows={len(features)} table={features_table}")
