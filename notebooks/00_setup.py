# Databricks notebook source
# MAGIC %md
# MAGIC Setup compartilhado: widgets, sys.path, catalog/schema.

# COMMAND ----------

import os
import sys
from pathlib import Path

dbutils.widgets.text("catalog", "financial_analytics")
dbutils.widgets.text("schema", "finance")
dbutils.widgets.text("volume", "finance_raw")
dbutils.widgets.text("start", "2024-01")
dbutils.widgets.text("end", "")  # vazio = último mês fechado
dbutils.widgets.text("rows_per_month", "200")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume")
START = dbutils.widgets.get("start")
from datetime import date

def _last_closed_month() -> str:
    today = date.today()
    year, month = (today.year, today.month - 1) if today.month > 1 else (today.year - 1, 12)
    return f"{year}-{month:02d}"

END = dbutils.widgets.get("end").strip() or _last_closed_month()
ROWS_PER_MONTH = int(dbutils.widgets.get("rows_per_month"))
VOLUME_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/{VOLUME}"

os.environ["FINANCE_CATALOG"] = CATALOG
os.environ["FINANCE_SCHEMA"] = SCHEMA
os.environ["FINANCE_VOLUME"] = VOLUME
os.environ["MODEL_NAME"] = f"{CATALOG}.{SCHEMA}.expense_forecast"

# COMMAND ----------

def _add_src() -> str:
    here = Path.cwd()
    searched = [here, *here.parents]
    for parent in searched:
        src = parent / "src"
        if (src / "finance_platform").exists():
            path = str(src)
            if path not in sys.path:
                sys.path.insert(0, path)
            return path
    raise FileNotFoundError("src/finance_platform não encontrado no workspace")

SRC_PATH = _add_src()
print(f"src={SRC_PATH} catalog={CATALOG} schema={SCHEMA} volume={VOLUME_PATH}")

# COMMAND ----------

spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")

from finance_platform.config import get_settings

settings = get_settings()
print(settings)
