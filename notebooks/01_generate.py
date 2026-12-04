# Databricks notebook source
# MAGIC %md
# MAGIC Gera CSVs mensais **sintéticos** no Volume UC (só em dev / demo).
# MAGIC Em produção esta task é pulada (`generate_synthetic=false`) e os CSVs reais chegam ao Volume.
# MAGIC A semente é fixa: meses já gerados saem idênticos (mesmo hash) e a ingestão os ignora;
# MAGIC só o mês novo é ingerido.

# COMMAND ----------

# MAGIC %run ./00_setup

# COMMAND ----------

from datetime import date
from pathlib import Path

from finance_platform.audit import audited
from finance_platform.generate import generate_dataset, write_monthly_csvs


def _parse_ym(value: str) -> date:
    year, month = value.split("-")
    return date(int(year), int(month), 1)


with audited("generate_csv") as audit:
    output = Path(VOLUME_PATH)
    output.mkdir(parents=True, exist_ok=True)
    dataset = generate_dataset(
        start=_parse_ym(START),
        end=_parse_ym(END),
        rows_per_month=ROWS_PER_MONTH,
        seed=42,
    )
    paths = write_monthly_csvs(dataset, output)
    audit.records_processed = len(paths)
    audit.extra = f"{START}..{END}"

display(spark.createDataFrame([(p.name, p.stat().st_size) for p in paths], ["file", "bytes"]))
print(f"wrote {len(paths)} files to {VOLUME_PATH} ({START}..{END})")
