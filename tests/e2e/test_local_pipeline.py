from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset, write_monthly_csvs
from finance_platform.ingest import ingest_directory
from finance_platform.insights import compute_monthly_facts
from finance_platform.predict import predict_next_month
from finance_platform.train import train_model


@pytest.mark.e2e
def test_local_monthly_cycle(tmp_path: Path):
    dataset = generate_dataset(date(2024, 1, 1), date(2025, 12, 1), rows_per_month=90, seed=9)
    write_monthly_csvs(dataset, tmp_path)
    inserted, errors, reports = ingest_directory(tmp_path)
    assert inserted["transaction_id"].is_unique
    assert sum(r.records_inserted for r in reports) == len(inserted)
    result = train_model(inserted, validation_months=3)
    preds = predict_next_month(result.model, inserted, "e2e-v1")
    facts = compute_monthly_facts(inserted, preds)
    assert facts["current_total"] > 0
    assert not preds.empty
    assert errors.empty or "error_reason" in errors.columns
