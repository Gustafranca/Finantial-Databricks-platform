# Databricks notebook source
# MAGIC %md
# MAGIC **Gate de promoção.** A versão recém-treinada só recebe o alias de produção se:
# MAGIC 1. tiver MAE menor que o baseline ingênuo ("mês que vem = mês passado"), e
# MAGIC 2. não for mais de 2% pior que a versão em produção.
# MAGIC Se não passar, a produção continua com a versão anterior e a task termina com status `SKIPPED` na auditoria.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from finance_platform.audit import audited
from finance_platform.train import current_alias_version, promotion_decision, set_alias

metrics_table = settings.table("model_metrics")

with audited("evaluate_promote") as audit:
    candidate = spark.sql(
        f"SELECT * FROM {metrics_table} WHERE baseline_mae IS NOT NULL ORDER BY generated_at DESC LIMIT 1"
    ).collect()
    if not candidate:
        raise RuntimeError("model_metrics sem a versão candidata — o treino não persistiu métricas")
    cand = candidate[0]

    prod_version = current_alias_version(settings.model_name, settings.model_alias)
    prod_mae = None
    if prod_version and prod_version != cand.model_version:
        prod_rows = spark.sql(
            f"SELECT mae FROM {metrics_table} WHERE model_version = '{prod_version}' "
            "ORDER BY generated_at DESC LIMIT 1"
        ).collect()
        prod_mae = float(prod_rows[0].mae) if prod_rows else None

    decision = promotion_decision(float(cand.mae), float(cand.baseline_mae), prod_mae)
    if decision.promote:
        set_alias(settings.model_name, cand.model_version, settings.model_alias)
        live = cand.model_version
    else:
        audit.status = "SKIPPED"
        live = prod_version
    if live is None:
        raise RuntimeError(f"nenhuma versão em produção e a candidata foi reprovada: {decision.reason}")

    audit.model_version = cand.model_version
    audit.extra = f"promoted={decision.promote} live=v{live} reason={decision.reason}"

print(
    f"candidate v{cand.model_version} mae={cand.mae:,.2f} baseline={cand.baseline_mae:,.2f} "
    f"production={prod_version} -> promoted={decision.promote} ({decision.reason}); live=v{live}"
)
