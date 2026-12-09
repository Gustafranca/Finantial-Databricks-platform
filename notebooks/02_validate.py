# Databricks notebook source
# MAGIC %md
# MAGIC **Quality gate antes da ingestão.** Valida só os arquivos novos (hash ainda não ingerido)
# MAGIC e falha a task se a taxa de inválidos passar do limiar — nada é gravado em `transactions`.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from pathlib import Path

from finance_platform.audit import audited
from finance_platform.ingest import discover_csv_files, file_fingerprint, known_fingerprints, read_csv
from finance_platform.validate import validate_transactions

with audited("validate_data") as audit:
    files = discover_csv_files(Path(VOLUME_PATH))
    if not files:
        raise RuntimeError(f"nenhum CSV YYYY-MM.csv em {VOLUME_PATH}")

    seen = known_fingerprints(settings)
    total = invalid = 0
    rows = []
    for path in files:
        fingerprint = file_fingerprint(path)
        if fingerprint in seen:
            continue
        result = validate_transactions(read_csv(path))
        n_all = len(result.valid) + len(result.invalid)
        total += n_all
        invalid += len(result.invalid)
        rows.append((path.name, fingerprint[:12], len(result.valid), len(result.invalid)))

    rate = 0.0 if total == 0 else invalid / total
    audit.records_processed = total
    audit.extra = f"new_files={len(rows)} invalid_rate={rate:.4f}"
    print(f"new_files={len(rows)} invalid_rate={rate:.4f} threshold={settings.invalid_rate_threshold}")
    if rows:
        display(spark.createDataFrame(rows, ["file", "fingerprint", "valid", "invalid"]))
    if rate > settings.invalid_rate_threshold:
        raise RuntimeError(f"QUALITY GATE FAILED invalid_rate={rate:.4f}")
