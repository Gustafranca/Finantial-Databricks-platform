from datetime import date

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset
from finance_platform.insights import build_chat_context, compute_monthly_facts, facts_to_bullets


@pytest.mark.unit
def test_insights_use_real_totals():
    data = generate_dataset(date(2025, 1, 1), date(2025, 3, 1), rows_per_month=100, seed=5)
    tx = pd.concat(data.values(), ignore_index=True)
    facts = compute_monthly_facts(tx)
    last = tx.loc[pd.to_datetime(tx["date"]).dt.to_period("M").astype(str) == facts["current_month"], "amount"].sum()
    assert facts["current_total"] == pytest.approx(round(float(last), 2))
    bullets = facts_to_bullets(facts)
    assert any(facts["current_month"] in b for b in bullets)


@pytest.mark.unit
def test_chat_context_is_compact_and_real():
    data = generate_dataset(date(2025, 1, 1), date(2025, 3, 1), rows_per_month=80, seed=7)
    tx = pd.concat(data.values(), ignore_index=True)
    context = build_chat_context(tx)
    assert "error" not in context
    assert context["n_transactions"] == len(tx)
    assert context["by_department"]
    assert context["by_category"]
    assert context["monthly_totals"]
    dept_sum = sum(row["current"] for row in context["by_department"])
    facts = compute_monthly_facts(tx)
    assert dept_sum == pytest.approx(facts["current_total"], rel=1e-6)
    dumped = str(context)
    assert "transaction_id" not in dumped


@pytest.mark.unit
def test_bullets_use_brazilian_percentages_not_raw_fractions():
    from finance_platform.insights import facts_to_bullets

    facts = {
        "current_month": "2026-11",
        "previous_month": "2026-10",
        "current_total": 938631.88,
        "mom_change_pct": -0.0049,
        "top_category": {"name": "Consultoria", "amount": 323489.33},
        "top_department": {"name": "Comercial", "amount": 264704.99},
        "fastest_growing_category": {"name": "Treinamento", "change_pct": 0.9794, "amount": 1.0},
    }
    text = " ".join(facts_to_bullets(facts))
    assert "R$ 938.631,88" in text
    assert "caíram 0,5%" in text
    assert "+97,9%" in text
    assert "0,0049" not in text and "0.9794" not in text
