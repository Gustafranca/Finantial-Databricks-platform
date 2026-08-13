# Databricks notebook source
# MAGIC %md
# MAGIC Confirma que o MERGE da ingestão populou Delta. Não relê CSV.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import build_audit, persist_audit

tx = settings.table("transactions")
count = spark.table(tx).count()
if count == 0:
    raise RuntimeError(f"{tx} está vazia após ingestão")

display(spark.sql(f"SELECT min(date) min_dt, max(date) max_dt, count(*) n, count(DISTINCT department) depts FROM {tx}"))
persist_audit(build_audit("finance-monthly", "update_delta", "SUCCESS", records_processed=count))
print(f"{tx} rows={count}")
