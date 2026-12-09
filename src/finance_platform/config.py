"""Configuração central. Sem segredos — apenas nomes e variáveis de ambiente."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env(name: str, default: str) -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    catalog: str = "financial_analytics"
    schema: str = "finance"
    volume: str = "finance_raw"
    warehouse_id: str = ""
    host: str = ""
    profile: str = "DEFAULT"
    local_mode: bool = False
    experiment_path: str = "/Shared/financial-analytics/expense-forecast"
    model_name: str = "financial_analytics.finance.expense_forecast"
    model_alias: str = "production"
    serving_endpoint: str = "expense-forecast"
    llm_endpoint: str = "databricks-meta-llama-3-3-70b-instruct"
    invalid_rate_threshold: float = 0.05

    @property
    def full_schema(self) -> str:
        return f"{self.catalog}.{self.schema}"

    @property
    def volume_path(self) -> str:
        return f"/Volumes/{self.catalog}/{self.schema}/{self.volume}"

    def table(self, name: str) -> str:
        return f"{self.full_schema}.{name}"


def _namespace() -> tuple[str, str]:
    """Catálogo/schema: FINANCE_CATALOG/SCHEMA ou, no App, derivados do recurso
    FINANCE_TRANSACTIONS_TABLE (catalog.schema.transactions via valueFrom)."""
    full = os.getenv("FINANCE_TRANSACTIONS_TABLE", "")
    if full.count(".") == 2:
        catalog, schema, _ = full.split(".")
        return _env("FINANCE_CATALOG", catalog), _env("FINANCE_SCHEMA", schema)
    return _env("FINANCE_CATALOG", "financial_analytics"), _env("FINANCE_SCHEMA", "finance")


def get_settings() -> Settings:
    catalog, schema = _namespace()
    return Settings(
        catalog=catalog,
        schema=schema,
        volume=_env("FINANCE_VOLUME", "finance_raw"),
        warehouse_id=_env("DATABRICKS_WAREHOUSE_ID", ""),
        host=_env("DATABRICKS_HOST", ""),
        profile=_env("DATABRICKS_CONFIG_PROFILE", "DEFAULT"),
        local_mode=_env("FINANCE_LOCAL_MODE", "false").lower() in {"1", "true", "yes"},
        experiment_path=_env(
            "MLFLOW_EXPERIMENT_PATH",
            "/Shared/financial-analytics/expense-forecast",
        ),
        model_name=_env("MODEL_NAME", f"{catalog}.{schema}.expense_forecast"),
        model_alias=_env("MODEL_ALIAS", "production"),
        serving_endpoint=_env("DATABRICKS_MODEL_ENDPOINT", "expense-forecast"),
        llm_endpoint=_env("DATABRICKS_LLM_ENDPOINT", "databricks-meta-llama-3-3-70b-instruct"),
        invalid_rate_threshold=float(_env("FINANCE_INVALID_RATE_THRESHOLD", "0.05")),
    )


TABLES = (
    "transactions",
    "predictions",
    "model_metrics",
    "audit",
    "ingestion_errors",
    "file_ingestions",
    "monthly_insights",
    "user_access",
    "monthly_features",
)

GROUPS = {
    "admin": "finance-admin",
    "manager": "finance-manager",
    "employee": "finance-employee",
}
