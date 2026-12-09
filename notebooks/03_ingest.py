# Databricks notebook source
# MAGIC %md
# MAGIC Ingestão idempotente: arquivos novos → validação por linha → MERGE em `transactions`.
# MAGIC Roda depois do quality gate (02_validate). Termina conferindo que a tabela não ficou vazia.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import Path

from finance_platform.audit import audited
from finance_platform.ingest import ingest_directory, load_existing_state, persist_on_databricks

with audited("ingest_csv") as audit:
    existing_ids, known_fps = load_existing_state(settings)
    inserted, errors, reports = ingest_directory(Path(VOLUME_PATH), existing_ids, known_fps)
    persist_on_databricks(inserted, errors, reports, settings)

    tx = settings.table("transactions")
    count = spark.table(tx).count()
    if count == 0:
        raise RuntimeError(f"{tx} está vazia após ingestão")

    new_reports = [r for r in reports if not r.skipped]
    audit.records_processed = sum(r.records_inserted for r in new_reports)
    audit.extra = f"new_files={len(new_reports)} table_rows={count}"

if new_reports:
    display(
        spark.createDataFrame(
            [
                (r.source_file, r.records_read, r.records_inserted, r.records_invalid, r.records_duplicate)
                for r in new_reports
            ],
            ["source_file", "read", "inserted", "invalid", "duplicate"],
        )
    )
display(spark.sql(f"SELECT min(date) min_dt, max(date) max_dt, count(*) n FROM {tx}"))
print(f"new_files={len(new_reports)} inserted={audit.records_processed} table_rows={count}")
