"""Acesso aos dados: Databricks SQL no workspace, pandas local no Docker.

Identidade: com `user_api_scopes: [sql]` no App, o Databricks envia o token do usuário
no header `x-forwarded-access-token`. As consultas usam esse token, então row filters e
column masks do Unity Catalog valem para quem abriu o App. Sem o header (modo local ou
scope não configurado) cai para o service principal do App e a UI avisa.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import streamlit as st


def _table_parts() -> tuple[str, str]:
    full = os.getenv("FINANCE_TRANSACTIONS_TABLE", "")  # catalog.schema.transactions (valueFrom)
    if full.count(".") == 2:
        catalog, schema, _ = full.split(".")
        return catalog, schema
    return os.getenv("FINANCE_CATALOG", "financial_analytics"), os.getenv("FINANCE_SCHEMA", "finance")


CATALOG, SCHEMA = _table_parts()
CACHE_TTL_SECONDS = 600


def local_mode() -> bool:
    return os.getenv("FINANCE_LOCAL_MODE", "false").lower() in {"1", "true", "yes"}


def _headers() -> dict:
    try:
        return {str(k).lower(): v for k, v in (st.context.headers or {}).items()}
    except Exception:
        return {}


def current_user() -> str:
    headers = _headers()
    return (
        headers.get("x-forwarded-email")
        or headers.get("x-forwarded-preferred-username")
        or os.getenv("DATABRICKS_USER")
        or os.getenv("USER")
        or "local-developer"
    )


def _user_token() -> str | None:
    return _headers().get("x-forwarded-access-token") or None


@dataclass(frozen=True)
class Identity:
    user: str
    mode: str  # "user" | "app" | "local"

    @property
    def label(self) -> str:
        return {
            "user": "consultas com a sua identidade — permissões do Unity Catalog aplicadas a você",
            "app": "consultas como service principal do App — filtros por usuário NÃO aplicados",
            "local": "modo local — dados de exemplo",
        }[self.mode]


def identity() -> Identity:
    if local_mode():
        return Identity(current_user(), "local")
    return Identity(current_user(), "user" if _user_token() else "app")


def table(name: str) -> str:
    return f"{CATALOG}.{SCHEMA}.{name}"


def _warehouse_id() -> str:
    warehouse = os.environ.get("DATABRICKS_WAREHOUSE_ID") or os.environ.get("SQL_WAREHOUSE_ID") or ""
    if not warehouse:
        raise RuntimeError("DATABRICKS_WAREHOUSE_ID não definido")
    return warehouse


@st.cache_resource(show_spinner=False)
def _config():
    from databricks.sdk.core import Config

    return Config()


def _connect(token: str | None):
    from databricks import sql

    cfg = _config()
    host = (cfg.host or os.environ.get("DATABRICKS_HOST", "")).replace("https://", "").rstrip("/")
    if not host:
        raise RuntimeError("DATABRICKS_HOST não definido no ambiente da App")
    http_path = f"/sql/1.0/warehouses/{_warehouse_id()}"
    if token:
        return sql.connect(server_hostname=host, http_path=http_path, access_token=token)
    return sql.connect(
        server_hostname=host, http_path=http_path, credentials_provider=lambda: cfg.authenticate
    )


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _cached_query(sql_text: str, identity_key: str, _token: str | None) -> pd.DataFrame:
    # identity_key entra na chave do cache: cada usuário tem o seu resultado (RLS)
    conn = _connect(_token)
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql_text)
            rows = cursor.fetchall()
            columns = [c[0] for c in cursor.description] if cursor.description else []
    finally:
        conn.close()
    return pd.DataFrame(rows, columns=columns)


def query(sql_text: str, cache: bool = True) -> pd.DataFrame:
    if local_mode():
        raise RuntimeError("query() não deve ser usada em local_mode")
    token = _user_token()
    key = hashlib.sha256((token or "app").encode()).hexdigest()[:16] + ":" + current_user()
    if cache:
        return _cached_query(sql_text, key, token)
    return _cached_query.__wrapped__(sql_text, key, token)


def _local_frame(name: str) -> pd.DataFrame:
    root = Path(__file__).resolve().parents[2] / "data" / "local"
    path = root / f"{name}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return pd.DataFrame()


def load_transactions() -> pd.DataFrame:
    if local_mode():
        return _local_frame("transactions")
    return query(
        "SELECT transaction_id, date, employee_id, department, category, vendor, amount, "
        f"payment_method, cost_center FROM {table('transactions')}"
    )


def load_predictions() -> pd.DataFrame:
    if local_mode():
        return _local_frame("predictions")
    return query(
        "SELECT target_month, department, category, predicted_amount, model_version, generated_at "
        f"FROM {table('predictions')}"
    )


def load_insights() -> pd.DataFrame:
    if local_mode():
        return _local_frame("insights")
    return query(
        f"SELECT * FROM {table('monthly_insights')} ORDER BY insight_month DESC, generated_at DESC LIMIT 5"
    )


def load_model_status() -> pd.DataFrame:
    """Última métrica por versão — para mostrar qual modelo gerou as previsões."""
    if local_mode():
        return pd.DataFrame()
    return query(
        f"SELECT model_version, mae, baseline_mae, r2, generated_at FROM {table('model_metrics')} "
        "WHERE model_version IS NOT NULL ORDER BY generated_at DESC LIMIT 5"
    )
