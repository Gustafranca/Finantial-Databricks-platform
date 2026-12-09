from datetime import date

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset
from finance_platform.schema import CATEGORIES, DEPARTMENTS, TRANSACTION_COLUMNS


@pytest.mark.unit
def test_generate_schema_and_volume():
    data = generate_dataset(date(2024, 1, 1), date(2024, 3, 1), rows_per_month=120, seed=1)
    assert set(data) == {"2024-01", "2024-02", "2024-03"}
    frame = pd.concat(data.values(), ignore_index=True)
    assert list(frame.columns) == TRANSACTION_COLUMNS
    assert frame["transaction_id"].is_unique
    assert set(frame["department"]).issubset(DEPARTMENTS)
    assert set(frame["category"]).issubset(CATEGORIES)
    assert (frame["amount"] > 0).all()
    assert len(frame) >= 200


@pytest.mark.unit
def test_seasonality_makes_marketing_higher_in_december():
    data = generate_dataset(date(2024, 1, 1), date(2024, 12, 1), rows_per_month=300, seed=7)
    jan = data["2024-01"]
    dec = data["2024-12"]
    jan_mkt = jan.loc[jan["category"] == "Marketing Digital", "amount"].sum()
    dec_mkt = dec.loc[dec["category"] == "Marketing Digital", "amount"].sum()
    assert dec_mkt > jan_mkt
