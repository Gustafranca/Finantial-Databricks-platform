"""IA: fatos agregados + SQL somente leitura. Não envia o dataset bruto ao LLM."""

from __future__ import annotations

import json
import os
import re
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
from finance_platform.schema import CATEGORIES, DEPARTMENTS
from finance_platform.sql_guard import UnsafeSQLError, sanitize_sql

from services.databricks_client import local_mode, query, table


def _brl(value: float) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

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


def _extract_llm_text(response) -> str:
    choices = getattr(response, "choices", None)
    if choices:
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None) if message is not None else None
        if content:
            return str(content).strip()
        text = getattr(choices[0], "text", None)
        if text:
            return str(text).strip()
    predictions = getattr(response, "predictions", None)
    if predictions:
        first = predictions[0]
        if isinstance(first, dict):
            return str(first.get("candidates", first.get("text", first)) ).strip()
        return str(first).strip()
    return ""


def _llm(messages: list[dict]) -> tuple[str, str | None]:
    if local_mode() or os.getenv("FINANCE_DISABLE_LLM", "").lower() in {"1", "true"}:
        return "", "llm_desabilitado"
    from databricks.sdk import WorkspaceClient

    settings = get_settings()
    try:
        client = WorkspaceClient()
        try:
            from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

            role_map = {
                "system": ChatMessageRole.SYSTEM,
                "user": ChatMessageRole.USER,
                "assistant": ChatMessageRole.ASSISTANT,
            }
            payload = [
                ChatMessage(role=role_map.get(m["role"], ChatMessageRole.USER), content=m["content"])
                for m in messages
            ]
            response = client.serving_endpoints.query(
                name=settings.llm_endpoint,
                messages=payload,
                max_tokens=600,
                temperature=0.1,
            )
        except Exception:
            response = client.serving_endpoints.query(
                name=settings.llm_endpoint,
                messages=messages,
                max_tokens=600,
                temperature=0.1,
            )
        return _extract_llm_text(response), None
    except Exception as exc:
        return "", f"{type(exc).__name__}: {exc}"


def _strip_sql_fences(sql_text: str) -> str:
    cleaned = sql_text.strip()
    cleaned = re.sub(r"^```(?:sql)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _growth(frame: pd.DataFrame, column: str) -> tuple[str, float, float] | None:
    work = frame.copy()
    work["date"] = pd.to_datetime(work["date"])
    work["month"] = work["date"].dt.to_period("M")
    months = sorted(work["month"].unique())
    if len(months) < 2:
        return None
    current, previous = months[-1], months[-2]
    now = work.loc[work["month"] == current].groupby(column)["amount"].sum()
    prev = work.loc[work["month"] == previous].groupby(column)["amount"].sum()
    ranked: list[tuple[str, float, float]] = []
    for key, value in now.items():
        base = float(prev.get(key, 0.0))
        if base > 0:
            ranked.append((str(key), (float(value) - base) / base, float(value)))
    if not ranked:
        return None
    return max(ranked, key=lambda item: item[1])


def _named_in(question: str, names: tuple[str, ...]) -> list[str]:
    lower = question.lower()
    return [name for name in names if name.lower() in lower]


def answer_from_data(question: str, transactions: pd.DataFrame, predictions: pd.DataFrame) -> str:
    """Resposta determinística a partir das tabelas já carregadas — varia com a pergunta."""
    facts = compute_monthly_facts(transactions, predictions)
    if facts.get("error"):
        return "Não há dados suficientes para responder."

    q = question.lower()
    depts = _named_in(question, DEPARTMENTS)
    cats = _named_in(question, CATEGORIES)

    if depts and ("compar" in q or " vs " in q or " e " in q) and len(depts) >= 2:
        lines = [f"Comparação pedida: {' vs '.join(depts)}."]
        for dept in depts:
            total = float(transactions.loc[transactions["department"] == dept, "amount"].sum())
            lines.append(f"{dept}: {_brl(total)} no período carregado.")
        return " ".join(lines)

    if "categoria" in q and ("cresci" in q or "aument" in q or "maior" in q):
        growth = _growth(transactions, "category")
        if growth:
            name, pct, amount = growth
            return (
                f"A categoria com maior crescimento no último mês foi {name} "
                f"({pct * 100:.1f}%, {_brl(amount)})."
            )
        top = facts["top_category"]
        return f"Sem histórico MoM suficiente. Maior categoria do mês: {top['name']} ({_brl(top['amount'])})."

    if "departamento" in q and ("cresci" in q or "aument" in q or "maior" in q):
        growth = _growth(transactions, "department")
        if growth:
            name, pct, amount = growth
            return (
                f"O departamento que mais aumentou as despesas no último mês foi {name} "
                f"({pct * 100:.1f}%, {_brl(amount)})."
            )
        top = facts["top_department"]
        return f"Sem histórico MoM suficiente. Maior departamento do mês: {top['name']} ({_brl(top['amount'])})."

    if any(word in q for word in ("previsto", "realizado", "previsão", "previsao", "diferen")):
        gap = facts.get("forecast_gap")
        if gap:
            return (
                f"Previsto {_brl(gap['predicted_total'])}, realizado {_brl(gap['actual_total'])}, "
                f"diferença {_brl(gap['difference'])}."
            )
        return "Ainda não há previsão casada com o mês atual nas tabelas carregadas."

    if any(word in q for word in ("anomalia", "padrão", "padrao", "fora")):
        anomalies = facts.get("anomalies") or []
        if anomalies:
            item = anomalies[0]
            return (
                f"Fora do padrão: {item['department']}/{item['category']} "
                f"em {_brl(item['amount'])} (z={item['zscore']})."
            )
        return "Nenhuma anomalia com |z| ≥ 2 no mês atual."

    if depts:
        lines = []
        for dept in depts:
            total = float(transactions.loc[transactions["department"] == dept, "amount"].sum())
            lines.append(f"{dept}: {_brl(total)}.")
        return " ".join(lines)

    if cats:
        lines = []
        for cat in cats:
            total = float(transactions.loc[transactions["category"] == cat, "amount"].sum())
            lines.append(f"{cat}: {_brl(total)}.")
        return " ".join(lines)

    if "por que" in q or "porque" in q:
        bits = facts_to_bullets(facts)
        growth_d = facts.get("fastest_growing_department")
        extra = (
            f" O principal motor foi {growth_d['name']} ({growth_d['change_pct'] * 100:.1f}%)."
            if growth_d
            else ""
        )
        return " ".join(bits) + extra

    return "Resumo do mês com base nos dados carregados: " + " ".join(facts_to_bullets(facts))


def monthly_insight_text(transactions: pd.DataFrame, predictions: pd.DataFrame) -> tuple[list[str], str]:
    facts = compute_monthly_facts(transactions, predictions)
    bullets = facts_to_bullets(facts)
    narrative, _ = _llm(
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
    data_answer = answer_from_data(question, transactions, predictions)
    sql_text, llm_error = _llm(
        [
            {"role": "system", "content": SYSTEM_SQL},
            {"role": "user", "content": question},
        ]
    )
    if not sql_text:
        return {
            "sql": None,
            "rows": None,
            "answer": data_answer,
            "mode": "dados",
            "note": llm_error,
        }

    try:
        safe_sql = sanitize_sql(_strip_sql_fences(sql_text), allowed_tables=ALLOWED_TABLES)
    except UnsafeSQLError as exc:
        return {
            "sql": sql_text,
            "rows": None,
            "answer": data_answer,
            "mode": "blocked",
            "note": str(exc),
        }

    if local_mode():
        return {
            "sql": safe_sql,
            "rows": None,
            "answer": data_answer,
            "mode": "dados",
            "note": "SQL gerado, execução no warehouse desabilitada no modo local.",
        }

    try:
        rows = query(safe_sql)
    except Exception as exc:
        return {
            "sql": safe_sql,
            "rows": None,
            "answer": data_answer,
            "mode": "sql_error",
            "note": str(exc),
        }

    explanation, _ = _llm(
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
        "answer": explanation or data_answer,
        "mode": "sql",
        "note": None,
    }
