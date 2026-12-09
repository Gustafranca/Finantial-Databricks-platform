"""IA: pergunta em português → consulta (SQL ou agregações) → resposta. Sem dataset bruto no LLM."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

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
from finance_platform.insights import build_chat_context, compute_monthly_facts, facts_to_bullets
from finance_platform.schema import CATEGORIES, DEPARTMENTS
from finance_platform.sql_guard import UnsafeSQLError, sanitize_sql
from services.databricks_client import local_mode, query


def _brl(value: float) -> str:
    return "R$ " + f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


SHORT_TABLES = ("transactions", "predictions", "monthly_insights", "model_metrics")

SYSTEM_PLAN = """Você é analista financeiro. O usuário não sabe SQL.
Recebe a pergunta e um JSON com agregações já calculadas nas tabelas de despesas.
Não invente números. Use só o JSON ou SQL nas tabelas permitidas.

Responda SOMENTE com JSON válido, um destes formatos:
{"mode":"answer","text":"resposta em português, clara, com os valores do JSON"}
{"mode":"sql","sql":"SELECT ..."}

Use mode=answer quando o JSON bastar (totais, ranking, MoM, previsto vs realizado, anomalias, fornecedores do mês, comparação de departamentos/categorias).
Use mode=sql só se a pergunta exigir um recorte que não está no JSON (dia específico, um vendor fora do top, employee_id, payment_method detalhado, mês antigo).

SQL:
- Apenas SELECT ou WITH
- Proibido: DROP DELETE UPDATE INSERT ALTER TRUNCATE MERGE CREATE GRANT
- Tabelas:
  financial_analytics.finance.transactions
    (transaction_id, date, employee_id, department, category, vendor, amount, payment_method, cost_center)
  financial_analytics.finance.predictions
    (prediction_date, target_month, department, category, predicted_amount, model_version, generated_at)
  financial_analytics.finance.monthly_insights
  financial_analytics.finance.model_metrics
- Prefira date_trunc('MONTH', date) para mês. Sem markdown.
"""

SYSTEM_EXPLAIN = """Explique o resultado da consulta em português, para quem não sabe SQL.
Não invente números fora da tabela. Se estiver vazia, diga que não há dados para esse recorte.
2 a 6 frases. Destaque os valores principais."""

SYSTEM_INSIGHT = (
    "Reescreva os fatos abaixo em 3-5 frases em português, como um resumo para a diretoria. "
    "Copie cada número exatamente como está escrito (valores em R$ e porcentagens já "
    "formatados). Não calcule, não converta e não invente números."
)


def _extract_llm_text(response) -> str:
    if isinstance(response, dict):
        payload = response
    elif hasattr(response, "as_dict"):
        try:
            payload = response.as_dict()
        except Exception:
            payload = None
    else:
        payload = None

    if isinstance(payload, dict):
        choices = payload.get("choices") or []
        if choices:
            first = choices[0] if isinstance(choices[0], dict) else {}
            message = first.get("message") or {}
            content = message.get("content") if isinstance(message, dict) else None
            text = _content_to_text(content) or _content_to_text(first.get("text"))
            if text:
                return text
        predictions = payload.get("predictions")
        if predictions:
            first = predictions[0]
            if isinstance(first, dict):
                candidates = first.get("candidates")
                if candidates and isinstance(candidates[0], dict):
                    return str(candidates[0].get("text") or candidates[0].get("content") or "").strip()
                return str(first.get("text") or first.get("content") or first).strip()
            return str(first).strip()

    choices = getattr(response, "choices", None)
    if choices:
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None) if message is not None else None
        text = _content_to_text(content)
        if text:
            return text
        text = _content_to_text(getattr(choices[0], "text", None))
        if text:
            return text
    predictions = getattr(response, "predictions", None)
    if predictions:
        first = predictions[0]
        if isinstance(first, dict):
            return str(first.get("candidates", first.get("text", first))).strip()
        return str(first).strip()
    return ""


def _content_to_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
            else:
                parts.append(str(item))
        return " ".join(p for p in parts if p).strip()
    return str(content).strip()


def _llm_disabled() -> bool:
    return os.getenv("FINANCE_DISABLE_LLM", "").lower() in {"1", "true", "yes"}


def _llm(messages: list[dict], max_tokens: int = 900) -> tuple[str, str | None]:
    if _llm_disabled():
        return "", "llm_desabilitado"

    settings = get_settings()
    errors: list[str] = []
    # HTTP first: o SDK 0.36+ falha ao parsear a resposta do foundation model (as_dict).
    text = _llm_http(messages, settings.llm_endpoint, max_tokens, errors)
    if text:
        return text, None
    text = _llm_sdk(messages, settings.llm_endpoint, max_tokens, errors)
    if text:
        return text, None
    return "", "; ".join(errors) or "llm_sem_resposta"


def _llm_sdk(messages: list[dict], endpoint: str, max_tokens: int, errors: list[str]) -> str:
    try:
        from databricks.sdk import WorkspaceClient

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
                name=endpoint,
                messages=payload,
                max_tokens=max_tokens,
                temperature=0.1,
            )
        except Exception as inner:
            errors.append(f"sdk_chat:{type(inner).__name__}")
            response = client.serving_endpoints.query(
                name=endpoint,
                messages=messages,
                max_tokens=max_tokens,
                temperature=0.1,
            )
        return _extract_llm_text(response)
    except Exception as exc:
        errors.append(f"sdk:{type(exc).__name__}: {exc}")
        return ""


def _llm_http(messages: list[dict], endpoint: str, max_tokens: int, errors: list[str]) -> str:
    try:
        from databricks.sdk.core import Config

        cfg = Config()
        host = (cfg.host or os.environ.get("DATABRICKS_HOST") or "").rstrip("/")
        if not host:
            errors.append("http:sem_host")
            return ""
        if not host.startswith("http"):
            host = f"https://{host}"
        body = json.dumps(
            {"messages": messages, "max_tokens": max_tokens, "temperature": 0.1}
        ).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        headers.update(cfg.authenticate())
        request = Request(
            f"{host}/serving-endpoints/{endpoint}/invocations",
            data=body,
            headers=headers,
            method="POST",
        )
        with urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return _extract_llm_text(payload)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300] if exc.fp else ""
        errors.append(f"http:{exc.code} {detail}".strip())
        return ""
    except (URLError, TimeoutError, Exception) as exc:
        errors.append(f"http:{type(exc).__name__}: {exc}")
        return ""


def _strip_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json|sql)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def parse_llm_plan(text: str) -> dict | None:
    if not text or not text.strip():
        return None
    cleaned = _strip_fences(text)
    data = None
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if match:
            try:
                data = json.loads(match.group())
            except json.JSONDecodeError:
                data = None
    if isinstance(data, dict):
        mode = str(data.get("mode") or "").lower()
        if mode == "answer" and str(data.get("text") or "").strip():
            return {"mode": "answer", "text": str(data["text"]).strip()}
        sql = data.get("sql") or data.get("query")
        if mode == "sql" and str(sql or "").strip():
            return {"mode": "sql", "sql": str(sql).strip()}
        if str(data.get("text") or "").strip() and not sql:
            return {"mode": "answer", "text": str(data["text"]).strip()}
    if re.match(r"^\s*(SELECT|WITH)\b", cleaned, flags=re.I):
        return {"mode": "sql", "sql": cleaned}
    if len(cleaned) > 20:
        return {"mode": "answer", "text": cleaned}
    return None


def qualify_sql(sql: str, catalog: str, schema: str) -> str:
    qualified = sql
    prefix = f"{catalog}.{schema}."
    for name in SHORT_TABLES:
        qualified = re.sub(
            rf"\b(FROM|JOIN)\s+(?:[\w]+\.)?{name}\b",
            rf"\1 {prefix}{name}",
            qualified,
            flags=re.I,
        )
        qualified = re.sub(
            rf"\b(FROM|JOIN)\s+{re.escape(prefix)}{name}\b",
            rf"\1 {prefix}{name}",
            qualified,
            flags=re.I,
        )
    return qualified


def _rows_to_text(rows: pd.DataFrame) -> str:
    if rows is None or rows.empty:
        return "A consulta não retornou linhas."
    preview = rows.head(12).copy()
    for col in preview.columns:
        if pd.api.types.is_numeric_dtype(preview[col]) and preview[col].abs().max() > 1:
            preview[col] = preview[col].map(lambda v: _brl(float(v)) if pd.notna(v) else v)
    lines = [" | ".join(str(c) for c in preview.columns)]
    for rec in preview.to_dict(orient="records"):
        lines.append(" | ".join(str(v) for v in rec.values()))
    extra = f" ({len(rows)} linhas no total)" if len(rows) > 12 else ""
    return "Resultado" + extra + ":\n" + "\n".join(lines)


def _prepare_sql(sql_text: str) -> str:
    settings = get_settings()
    stripped = _strip_fences(sql_text)
    qualified = qualify_sql(stripped, settings.catalog, settings.schema)
    return sanitize_sql(
        qualified,
        allowed_tables=tuple(f"{settings.catalog}.{settings.schema}.{t}" for t in SHORT_TABLES),
        default_namespace=(settings.catalog, settings.schema),
        max_rows=1000,
    )


def _run_sql(question: str, sql_text: str) -> dict:
    try:
        safe_sql = _prepare_sql(sql_text)
    except UnsafeSQLError as exc:
        return {"ok": False, "sql": sql_text, "error": str(exc), "blocked": True}

    if local_mode():
        return {
            "ok": False,
            "sql": safe_sql,
            "error": "SQL gerado, mas o warehouse não está disponível no modo local.",
            "blocked": False,
        }

    try:
        rows = query(safe_sql)
    except Exception as exc:
        return {"ok": False, "sql": safe_sql, "error": str(exc), "blocked": False}

    explanation, _ = _llm(
        [
            {"role": "system", "content": SYSTEM_EXPLAIN},
            {
                "role": "user",
                "content": (
                    f"Pergunta: {question}\nSQL: {safe_sql}\n"
                    f"Resultado (até 40 linhas): {rows.head(40).to_json(orient='records', date_format='iso')}"
                ),
            },
        ],
        max_tokens=700,
    )
    return {
        "ok": True,
        "sql": safe_sql,
        "rows": rows,
        "answer": explanation or _rows_to_text(rows),
    }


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
            {"role": "system", "content": SYSTEM_INSIGHT},
            {"role": "user", "content": "\n".join(f"- {b}" for b in bullets)},
        ],
        max_tokens=500,
    )
    if not narrative:
        narrative = " ".join(bullets)
    return bullets, narrative


def answer_question(question: str, transactions: pd.DataFrame, predictions: pd.DataFrame) -> dict:
    fallback = answer_from_data(question, transactions, predictions)
    context = build_chat_context(transactions, predictions)
    plan_text, llm_error = _llm(
        [
            {"role": "system", "content": SYSTEM_PLAN},
            {
                "role": "user",
                "content": (
                    f"Pergunta: {question}\n\n"
                    f"Dados agregados:\n{json.dumps(context, ensure_ascii=False, default=str)}"
                ),
            },
        ],
        max_tokens=900,
    )
    plan = parse_llm_plan(plan_text)
    if not plan:
        return {
            "sql": None,
            "rows": None,
            "answer": fallback,
            "mode": "dados",
            "note": llm_error,
        }

    if plan["mode"] == "answer":
        return {
            "sql": None,
            "rows": None,
            "answer": plan["text"],
            "mode": "ia",
            "note": None,
        }

    executed = _run_sql(question, plan["sql"])
    if executed.get("ok"):
        return {
            "sql": executed["sql"],
            "rows": executed["rows"],
            "answer": executed["answer"],
            "mode": "sql",
            "note": None,
        }

    if executed.get("blocked") or executed.get("error"):
        retry_text, _ = _llm(
            [
                {"role": "system", "content": SYSTEM_PLAN},
                {
                    "role": "user",
                    "content": (
                        f"Pergunta: {question}\n"
                        f"O SQL foi rejeitado ou falhou: {executed.get('error')}\n"
                        f"SQL tentado: {executed.get('sql')}\n"
                        "Gere outro JSON. Prefira mode=answer com o JSON de dados se possível.\n"
                        f"Dados agregados:\n{json.dumps(context, ensure_ascii=False, default=str)}"
                    ),
                },
            ],
            max_tokens=900,
        )
        retry = parse_llm_plan(retry_text)
        if retry and retry["mode"] == "answer":
            return {
                "sql": executed.get("sql"),
                "rows": None,
                "answer": retry["text"],
                "mode": "ia",
                "note": executed.get("error"),
            }
        if retry and retry["mode"] == "sql":
            second = _run_sql(question, retry["sql"])
            if second.get("ok"):
                return {
                    "sql": second["sql"],
                    "rows": second["rows"],
                    "answer": second["answer"],
                    "mode": "sql",
                    "note": None,
                }

    return {
        "sql": executed.get("sql"),
        "rows": None,
        "answer": fallback,
        "mode": "dados",
        "note": executed.get("error") or llm_error,
    }
