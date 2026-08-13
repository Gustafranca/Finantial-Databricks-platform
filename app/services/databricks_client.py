"""Acesso aos dados: Databricks SQL no workspace, pandas local no Docker."""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

CATALOG = os.getenv("FINANCE_CATALOG", "financial_analytics")
SCHEMA = os.getenv("FINANCE_SCHEMA", "finance")


def local_mode() -> bool:
    return os.getenv("FINANCE_LOCAL_MODE", "false").lower() in {"1", "true", "yes"}


def _headers() -> dict:
    try:
        import streamlit as st

        return {str(k).lower(): v for k, v in (st.context.headers or {}).items()}
    except Exception:
        return {}


def current_user() -> str:
    headers = _headers()
    return (
        headers.get("x-forwarded-email")
        or os.getenv("DATABRICKS_USER")
        or os.getenv("USER")
        or "local-developer"
    )


def table(name: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{name}"


def _warehouse_id() -> str:
    warehouse = os.environ.get("DATABRICKS_WAREHOUSE_ID") or os.environ.get("SQL_WAREHOUSE_ID") or ""
    if not warehouse:
        raise RuntimeError("DATABRICKS_WAREHOUSE_ID não definido")
    return warehouse


def _sql_connection():
    from databricks import sql
    from databricks.sdk.core import Config

    # Identidade da App (service principal). O token OBO do usuário
    # (X-Forwarded-Access-Token) falha no warehouse com RequestError.
    cfg = Config()
    host = (cfg.host or os.environ.get("DATABRICKS_HOST", "")).replace("https://", "")
    if not host:
        raise RuntimeError("DATABRICKS_HOST não definido no ambiente da App")
    return sql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{_warehouse_id()}",
        credentials_provider=lambda: cfg.authenticate,
    )


def query(sql_text: str) -> pd.DataFrame:
    if local_mode():
        raise RuntimeError("query() não deve ser usada em local_mode")
    conn = _sql_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql_text)
            rows = cursor.fetchall()
            columns = [c[0] for c in cursor.description] if cursor.description else []
    finally:
        conn.close()
    return pd.DataFrame(rows, columns=columns)


def _local_frame(name: str) -> pd.DataFrame:
    root = Path(__file__).resolve().parents[2] / "data" / "local"
    path = root / f"{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return pd.DataFrame()


def load_transactions() -> pd.DataFrame:
    if local_mode():
        return _local_frame("transactions")
    return query(f"SELECT * FROM {table('transactions')}")


def load_predictions() -> pd.DataFrame:
    if local_mode():
        return _local_frame("predictions")
    return query(f"SELECT * FROM {table('predictions')}")


def load_insights() -> pd.DataFrame:
    if local_mode():
        return _local_frame("insights")
    return query(
        f"SELECT * FROM {table('monthly_insights')} ORDER BY generated_at DESC LIMIT 5"
    )
