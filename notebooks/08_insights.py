# Databricks notebook source
# MAGIC %md
# MAGIC Insights do mês a partir das tabelas Delta. Números não são inventados.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

import json

from finance_platform.audit import build_audit, persist_audit
from finance_platform.insights import compute_monthly_facts, facts_to_bullets

tx = spark.table(settings.table("transactions")).toPandas()
preds = spark.table(settings.table("predictions")).toPandas()
facts = compute_monthly_facts(tx, preds)
bullets = facts_to_bullets(facts)

insights = spark.createDataFrame(
    [
        {
            "insight_month": facts.get("current_month"),
            "facts_json": json.dumps(facts),
            "bullets": " | ".join(bullets),
            "generated_at": facts.get("generated_at"),
            "model_version": f"{settings.model_name}@{settings.model_alias}",
        }
    ]
)
insights.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(settings.table("monthly_insights"))
display(insights)

persist_audit(
    build_audit(
        "finance-monthly",
        "update_ai_insights",
        "SUCCESS",
        model_version=f"{settings.model_name}@{settings.model_alias}",
        extra=facts.get("current_month"),
    )
)
print("\n".join(bullets))
