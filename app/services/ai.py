"""IA: fatos agregados + SQL somente leitura. Não envia o dataset bruto ao LLM."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pandas as pd

def _ensure_src() -> None:
    here = Path(__file__).resolve()
    for candidate in (
        here.parents[2] / "src",
        Path("/app/python/source_code/src"),
        Path("src"),
    ):
        if (candidate / "finance_platform").is_dir():
            path = str(candidate.resolve())
            if path not in sys.path:
                sys.path.insert(0, path)
            return


_ensure_src()

from finance_platform.config import get_settings
from finance_platform.insights import compute_monthly_facts, facts_to_bullets
from finance_platform.sql_guard import UnsafeSQLError, sanitize_sql

from services.databricks_client import local_mode, query, table

ALLOWED_TABLES = (
    table("transactions"),
    table("predictions"),
    table("monthly_insights"),
    table("model_metrics"),
    "transactions",
    "predictions",
    "monthly_insights",
    "model_metrics",
)

SYSTEM_SQL = """Você gera SQL Databricks apenas de leitura.
Regras:
- Apenas SELECT ou WITH
- Proibido: DROP DELETE UPDATE INSERT ALTER TRUNCATE MERGE CREATE GRANT
- Use somente estas tabelas:
  financial_analytics.finance.transactions
  financial_analytics.finance.predictions
  financial_analytics.finance.monthly_insights
  financial_analytics.finance.model_metrics
- Colunas de transactions: transaction_id, date, employee_id, department, category, vendor, amount, payment_method, cost_center
- Colunas de predictions: prediction_date, target_month, department, category, predicted_amount, model_version, generated_at
- Responda SOMENTE com o SQL, sem markdown.
"""


def _llm(messages: list[dict]) -> str:
    if local_mode() or os.getenv("FINANCE_DISABLE_LLM", "").lower() in {"1", "true"}:
        return ""
    from databricks.sdk import WorkspaceClient

    settings = get_settings()
    try:
        client = WorkspaceClient()
        response = client.serving_endpoints.query(
            name=settings.llm_endpoint,
            messages=messages,
            max_tokens=600,
            temperature=0.1,
        )
        content = response.choices[0].message.content
        return (content or "").strip()
    except Exception:
        return ""


def monthly_insight_text(transactions: pd.DataFrame, predictions: pd.DataFrame) -> tuple[list[str], str]:
    facts = compute_monthly_facts(transactions, predictions)
    bullets = facts_to_bullets(facts)
    narrative = _llm(
        [
            {
                "role": "system",
                "content": "Reescreva os fatos abaixo em 3-5 frases em português. Não invente números. Use apenas os valores fornecidos.",
            },
            {"role": "user", "content": json.dumps(facts, ensure_ascii=False)},
        ]
    )
    if not narrative:
        narrative = " ".join(bullets)
    return bullets, narrative


def answer_question(question: str, transactions: pd.DataFrame, predictions: pd.DataFrame) -> dict:
    sql_text = _llm(
        [
            {"role": "system", "content": SYSTEM_SQL},
            {"role": "user", "content": question},
        ]
    )
    if not sql_text:
        facts = compute_monthly_facts(transactions, predictions)
        return {
            "sql": None,
            "rows": None,
            "answer": "\n".join(facts_to_bullets(facts)),
            "mode": "facts_fallback",
        }

    try:
        safe_sql = sanitize_sql(sql_text, allowed_tables=ALLOWED_TABLES)
    except UnsafeSQLError as exc:
        return {"sql": sql_text, "rows": None, "answer": f"SQL bloqueado: {exc}", "mode": "blocked"}

    if local_mode():
        return {
            "sql": safe_sql,
            "rows": None,
            "answer": "Modo local: SQL validado, execução no warehouse desabilitada.",
            "mode": "local_guard",
        }

    try:
        rows = query(safe_sql)
    except Exception as exc:
        return {
            "sql": safe_sql,
            "rows": None,
            "answer": f"Falha ao executar SQL: {exc}",
            "mode": "sql_error",
        }

    explanation = _llm(
        [
            {
                "role": "system",
                "content": "Explique o resultado em português. Não invente números fora da tabela.",
            },
            {
                "role": "user",
                "content": f"Pergunta: {question}\nSQL: {safe_sql}\nResultado: {rows.head(50).to_json(orient='records')}",
            },
        ]
    )
    return {
        "sql": safe_sql,
        "rows": rows,
        "answer": explanation or rows.head(20).to_string(index=False),
        "mode": "sql",
    }
