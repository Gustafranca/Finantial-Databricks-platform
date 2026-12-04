# Databricks notebook source
# MAGIC %md
# MAGIC Insights do mês a partir das tabelas Delta. Números não são inventados.
# MAGIC Um registro por mês em `monthly_insights` (re-execução substitui o do mesmo mês).

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

import json
from datetime import datetime, timezone

import pandas as pd

from finance_platform.audit import audited
from finance_platform.delta import monthly_spend, replace_where
from finance_platform.insights import compute_monthly_facts, facts_to_bullets
from finance_platform.train import current_alias_version

with audited("update_ai_insights") as audit:
    monthly = monthly_spend(spark, settings.table("transactions"))
    preds = spark.table(settings.table("predictions")).toPandas()
    facts = compute_monthly_facts(None, preds, monthly=monthly)
    bullets = facts_to_bullets(facts)
    version = current_alias_version(settings.model_name, settings.model_alias)

    insights = pd.DataFrame(
        [
            {
                "insight_month": facts.get("current_month"),
                "facts_json": json.dumps(facts, ensure_ascii=False),
                "bullets": " | ".join(bullets),
                "generated_at": datetime.now(timezone.utc),
                "model_version": version,
            }
        ]
    )
    replace_where(spark, insights, settings.table("monthly_insights"), "insight_month")
    audit.model_version = version
    audit.extra = facts.get("current_month")

display(spark.table(settings.table("monthly_insights")).orderBy("insight_month", ascending=False).limit(3))
print("\n".join(bullets))
