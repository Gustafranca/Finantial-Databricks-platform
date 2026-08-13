# Databricks notebook source
# MAGIC %md
# MAGIC Aplica alias production no modelo Unity Catalog.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import build_audit, persist_audit
from finance_platform.train import set_production_alias

version = set_production_alias(settings.model_name, settings.model_alias)
persist_audit(
    build_audit(
        "finance-monthly",
        "register_model",
        "SUCCESS",
        model_version=version,
        extra=f"alias={settings.model_alias}",
    )
)
print(f"{settings.model_name}@{settings.model_alias} -> version={version}")
