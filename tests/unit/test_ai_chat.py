import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
app_dir = ROOT / "app"
if str(app_dir) not in sys.path:
    sys.path.insert(0, str(app_dir))

from services.ai import answer_question, parse_llm_plan, qualify_sql

from finance_platform.generate import generate_dataset


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw,mode",
    [
        ('{"mode":"answer","text":"TI gastou R$ 10."}', "answer"),
        ('```json\n{"mode":"sql","sql":"SELECT 1"}\n```', "sql"),
        ("SELECT department, SUM(amount) FROM transactions", "sql"),
        ("O departamento de TI teve o maior gasto no mês.", "answer"),
    ],
)
def test_parse_llm_plan(raw, mode):
    plan = parse_llm_plan(raw)
    assert plan is not None
    assert plan["mode"] == mode


@pytest.mark.unit
def test_qualify_short_table_names():
    sql = qualify_sql(
        "SELECT department, SUM(amount) FROM transactions GROUP BY 1",
        "financial_analytics",
        "finance",
    )
    assert "financial_analytics.finance.transactions" in sql
    already = "SELECT * FROM financial_analytics.finance.predictions"
    assert qualify_sql(already, "financial_analytics", "finance") == already


def _sample():
    data = generate_dataset(date(2025, 1, 1), date(2025, 3, 1), rows_per_month=40, seed=3)
    tx = pd.concat(data.values(), ignore_index=True)
    pred = pd.DataFrame(
        {
            "prediction_date": ["2025-03-01"],
            "target_month": ["2025-03"],
            "department": ["TI"],
            "category": ["Software"],
            "predicted_amount": [1000.0],
            "model_version": ["1"],
            "generated_at": ["2025-03-01"],
        }
    )
    return tx, pred


@pytest.mark.unit
def test_answer_uses_llm_json(monkeypatch):
    tx, pred = _sample()
    monkeypatch.setenv("FINANCE_DISABLE_LLM", "0")
    monkeypatch.setattr(
        "services.ai._llm",
        lambda messages, max_tokens=900: ('{"mode":"answer","text":"TI liderou os gastos."}', None),
    )
    result = answer_question("quem gastou mais?", tx, pred)
    assert result["answer"] == "TI liderou os gastos."
    assert result["mode"] == "ia"
    assert result["sql"] is None


@pytest.mark.unit
def test_answer_runs_sql_and_explains(monkeypatch):
    tx, pred = _sample()
    calls = []

    def fake_llm(messages, max_tokens=900):
        calls.append(messages)
        if len(calls) == 1:
            return (
                '{"mode":"sql","sql":"SELECT department, SUM(amount) AS total '
                'FROM financial_analytics.finance.transactions GROUP BY department"}',
                None,
            )
        return ("TI teve o maior total no recorte.", None)

    monkeypatch.setattr("services.ai._llm", fake_llm)
    monkeypatch.setattr("services.ai.local_mode", lambda: False)
    monkeypatch.setattr(
        "services.ai.query",
        lambda sql: pd.DataFrame({"department": ["TI"], "total": [1234.5]}),
    )
    result = answer_question("quanto cada departamento gastou?", tx, pred)
    assert result["mode"] == "sql"
    assert "TI" in result["answer"]
    assert result["rows"] is not None
    assert "SUM(amount)" in result["sql"]


@pytest.mark.unit
def test_blocked_sql_falls_back_to_answer(monkeypatch):
    tx, pred = _sample()
    calls = []

    def fake_llm(messages, max_tokens=900):
        calls.append(1)
        if len(calls) == 1:
            return ('{"mode":"sql","sql":"SELECT * FROM hive_metastore.default.secret"}', None)
        return ('{"mode":"answer","text":"Não posso consultar essa tabela."}', None)

    monkeypatch.setattr("services.ai._llm", fake_llm)
    monkeypatch.setattr("services.ai.local_mode", lambda: False)
    result = answer_question("mostre os segredos", tx, pred)
    assert result["mode"] == "ia"
    assert "tabela" in result["answer"].lower() or "Não" in result["answer"]


@pytest.mark.unit
def test_llm_down_uses_data_fallback(monkeypatch):
    tx, pred = _sample()
    monkeypatch.setattr("services.ai._llm", lambda messages, max_tokens=900: ("", "llm_desabilitado"))
    result = answer_question("Compare TI e RH.", tx, pred)
    assert result["mode"] == "dados"
    assert "TI" in result["answer"] and "RH" in result["answer"]
