from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from finance_platform.generate import generate_dataset, write_monthly_csvs
from finance_platform.ingest import file_fingerprint, ingest_directory, ingest_frame
from finance_platform.schema import TRANSACTION_COLUMNS
from finance_platform.validate import drop_duplicates, validate_transactions


@pytest.mark.unit
def test_invalid_rows_are_separated():
    good = pd.DataFrame(
        [
            {
                "transaction_id": "TXN-1",
                "date": "2024-01-10",
                "employee_id": "EMP-0001",
                "department": "TI",
                "category": "Software",
                "vendor": "Atlassian",
                "amount": 100.0,
                "payment_method": "Boleto",
                "cost_center": "CC-TI-01",
            }
        ]
    )
    bad = good.copy()
    bad["transaction_id"] = "TXN-2"
    bad["amount"] = -10
    frame = pd.concat([good, bad], ignore_index=True)
    result = validate_transactions(frame)
    assert len(result.valid) == 1
    assert len(result.invalid) == 1
    assert "invalid_amount" in result.invalid.iloc[0]["error_reason"]


@pytest.mark.unit
def test_missing_columns():
    result = validate_transactions(pd.DataFrame({"amount": [1]}))
    assert result.errors
    assert result.valid.empty


@pytest.mark.unit
def test_drop_duplicates_internal_and_existing():
    frame = pd.DataFrame(
        {
            "transaction_id": ["A", "A", "B"],
            **{c: ["x"] * 3 for c in TRANSACTION_COLUMNS if c != "transaction_id"},
        }
    )
    fresh, dups = drop_duplicates(frame, existing_ids={"B"})
    assert list(fresh["transaction_id"]) == ["A"]
    assert len(dups) == 2


@pytest.mark.unit
def test_idempotent_fingerprint(tmp_path: Path):
    dataset = generate_dataset(date(2024, 1, 1), date(2024, 1, 1), rows_per_month=40, seed=3)
    write_monthly_csvs(dataset, tmp_path)
    path = tmp_path / "2024-01.csv"
    fp = file_fingerprint(path)
    first, _, reports1 = ingest_directory(tmp_path)
    second, _, reports2 = ingest_directory(tmp_path, existing_ids=set(first["transaction_id"]), known_fingerprints={fp})
    assert reports1[0].records_inserted > 0
    assert reports2[0].skipped
    assert second.empty


@pytest.mark.unit
def test_ingest_frame_skips_known_file():
    frame = pd.DataFrame(columns=TRANSACTION_COLUMNS)
    _, _, report = ingest_frame(frame, set(), "2024-01.csv", "abc", already_ingested=True)
    assert report.skipped
    assert report.records_inserted == 0
