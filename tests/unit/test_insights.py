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
