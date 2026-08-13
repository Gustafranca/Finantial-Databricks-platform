# Databricks notebook source
# MAGIC %md
# MAGIC Quality gate: falha a task se a taxa de inválidos exceder o limiar.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import Path

from finance_platform.audit import build_audit, persist_audit
from finance_platform.ingest import discover_csv_files, file_fingerprint, read_csv
from finance_platform.validate import validate_transactions

files = discover_csv_files(Path(VOLUME_PATH))
if not files:
    raise RuntimeError(f"nenhum CSV YYYY-MM.csv em {VOLUME_PATH}")

total = invalid = 0
rows = []
for path in files:
    result = validate_transactions(read_csv(path))
    n_all = len(result.valid) + len(result.invalid)
    total += n_all
    invalid += len(result.invalid)
    rows.append((path.name, file_fingerprint(path)[:12], len(result.valid), len(result.invalid)))

rate = 0.0 if total == 0 else invalid / total
display(spark.createDataFrame(rows, ["file", "fingerprint", "valid", "invalid"]))
print(f"invalid_rate={rate:.4f} threshold={settings.invalid_rate_threshold}")

persist_audit(
    build_audit(
        "finance-monthly",
        "validate_data",
        "SUCCESS" if rate <= settings.invalid_rate_threshold else "FAILED",
        records_processed=total,
        extra=f"invalid_rate={rate:.4f}",
    )
)

if rate > settings.invalid_rate_threshold:
    raise RuntimeError(f"QUALITY GATE FAILED invalid_rate={rate:.4f}")
