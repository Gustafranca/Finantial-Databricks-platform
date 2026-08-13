# Databricks notebook source
# MAGIC %md
# MAGIC Lê o Volume com Spark/POSIX, valida e faz MERGE em transactions.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import Path

from finance_platform.audit import build_audit, persist_audit
from finance_platform.ingest import ingest_directory, load_existing_state, persist_on_databricks

existing_ids, known_fps = load_existing_state(settings)
inserted, errors, reports = ingest_directory(Path(VOLUME_PATH), existing_ids, known_fps)
persist_on_databricks(inserted, errors, reports, settings)

summary = spark.createDataFrame(
    [
        {
            "source_file": r.source_file,
            "skipped": r.skipped,
            "records_read": r.records_read,
            "records_inserted": r.records_inserted,
            "records_invalid": r.records_invalid,
            "records_duplicate": r.records_duplicate,
        }
        for r in reports
    ]
)
display(summary)

persist_audit(
    build_audit(
        "finance-monthly",
        "ingest_csv",
        "SUCCESS",
        records_processed=sum(r.records_inserted for r in reports),
    )
)
print(f"inserted={sum(r.records_inserted for r in reports)} invalid={sum(r.records_invalid for r in reports)}")
