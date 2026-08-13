from datetime import date

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset
from finance_platform.insights import compute_monthly_facts, facts_to_bullets


@pytest.mark.unit
def test_insights_use_real_totals():
    data = generate_dataset(date(2025, 1, 1), date(2025, 3, 1), rows_per_month=100, seed=5)
    tx = pd.concat(data.values(), ignore_index=True)
    facts = compute_monthly_facts(tx)
    last = tx.loc[pd.to_datetime(tx["date"]).dt.to_period("M").astype(str) == facts["current_month"], "amount"].sum()
    assert facts["current_total"] == pytest.approx(round(float(last), 2))
    bullets = facts_to_bullets(facts)
    assert any(facts["current_month"] in b for b in bullets)
