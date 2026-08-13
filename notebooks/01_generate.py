# Databricks notebook source
# MAGIC %md
# MAGIC Gera CSVs mensais no Volume UC. Fonte oficial do landing.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from datetime import date
from pathlib import Path

from finance_platform.audit import build_audit, persist_audit
from finance_platform.generate import generate_dataset, write_monthly_csvs

def _parse_ym(value: str) -> date:
    year, month = value.split("-")
    return date(int(year), int(month), 1)

output = Path(VOLUME_PATH)
output.mkdir(parents=True, exist_ok=True)

dataset = generate_dataset(
    start=_parse_ym(START),
    end=_parse_ym(END),
    rows_per_month=ROWS_PER_MONTH,
    seed=42,
)
paths = write_monthly_csvs(dataset, output)
display(spark.createDataFrame([(p.name, p.stat().st_size) for p in paths], ["file", "bytes"]))

persist_audit(build_audit("finance-monthly", "generate_csv", "SUCCESS", records_processed=len(paths)))
print(f"wrote {len(paths)} files to {VOLUME_PATH}")
