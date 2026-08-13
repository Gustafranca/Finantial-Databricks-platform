"""Validação de schema, tipos e regras de negócio — sem Spark."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from finance_platform.schema import (
    CATEGORIES,
    DEPARTMENTS,
    PAYMENT_METHODS,
    TRANSACTION_COLUMNS,
    coerce_transactions,
)


@dataclass
class ValidationResult:
    valid: pd.DataFrame
    invalid: pd.DataFrame
    errors: list[str] = field(default_factory=list)

    @property
    def invalid_rate(self) -> float:
        total = len(self.valid) + len(self.invalid)
        return 0.0 if total == 0 else len(self.invalid) / total


def _reason_mask(frame: pd.DataFrame) -> pd.Series:
    reasons = pd.Series([""] * len(frame), index=frame.index, dtype="object")

    missing_id = frame["transaction_id"].isna() | (frame["transaction_id"].astype(str).str.strip() == "")
    reasons.loc[missing_id] += "missing_transaction_id;"

    bad_date = frame["date"].isna()
    reasons.loc[bad_date] += "invalid_date;"

    bad_amount = frame["amount"].isna() | (frame["amount"] <= 0)
    reasons.loc[bad_amount] += "invalid_amount;"

    bad_dept = ~frame["department"].isin(DEPARTMENTS)
    reasons.loc[bad_dept] += "unknown_department;"

    bad_cat = ~frame["category"].isin(CATEGORIES)
    reasons.loc[bad_cat] += "unknown_category;"

    bad_pay = ~frame["payment_method"].isin(PAYMENT_METHODS)
    reasons.loc[bad_pay] += "unknown_payment_method;"

    missing_emp = frame["employee_id"].isna() | (frame["employee_id"].astype(str).str.strip() == "")
    reasons.loc[missing_emp] += "missing_employee_id;"

    missing_vendor = frame["vendor"].isna() | (frame["vendor"].astype(str).str.strip() == "")
    reasons.loc[missing_vendor] += "missing_vendor;"

    return reasons


def validate_transactions(frame: pd.DataFrame) -> ValidationResult:
    errors: list[str] = []
    missing_cols = [c for c in TRANSACTION_COLUMNS if c not in frame.columns]
    if missing_cols:
        errors.append(f"missing_columns:{','.join(missing_cols)}")
        empty = coerce_transactions(pd.DataFrame())
        invalid = frame.copy()
        invalid["error_reason"] = "missing_columns"
        return ValidationResult(valid=empty, invalid=invalid, errors=errors)

    coerced = coerce_transactions(frame)
    reasons = _reason_mask(coerced)
    ok = reasons.eq("")
    valid = coerced.loc[ok].copy()
    invalid = coerced.loc[~ok].copy()
    invalid["error_reason"] = reasons.loc[~ok].astype("string")
    return ValidationResult(valid=valid, invalid=invalid, errors=errors)


def drop_duplicates(frame: pd.DataFrame, existing_ids: set[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Remove duplicatas internas e IDs já ingeridos. Retorna (novos, duplicados)."""
    working = frame.copy()
    internal_dup = working.duplicated(subset=["transaction_id"], keep="first")
    if existing_ids:
        already = working["transaction_id"].isin(existing_ids)
    else:
        already = pd.Series(False, index=working.index)
    duplicated = working.loc[internal_dup | already].copy()
    fresh = working.loc[~(internal_dup | already)].copy()
    return fresh, duplicated
