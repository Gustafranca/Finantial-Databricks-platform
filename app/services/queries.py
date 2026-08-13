from __future__ import annotations

import pandas as pd


def apply_filters(
    frame: pd.DataFrame,
    departments: list[str] | None = None,
    categories: list[str] | None = None,
    vendors: list[str] | None = None,
    start=None,
    end=None,
) -> pd.DataFrame:
    out = frame.copy()
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"])
        if start is not None:
            out = out.loc[out["date"] >= pd.to_datetime(start)]
        if end is not None:
            out = out.loc[out["date"] <= pd.to_datetime(end)]
    if departments:
        out = out.loc[out["department"].isin(departments)]
    if categories:
        out = out.loc[out["category"].isin(categories)]
    if vendors and "vendor" in out.columns:
        out = out.loc[out["vendor"].isin(vendors)]
    return out


def monthly_totals(frame: pd.DataFrame) -> pd.DataFrame:
    work = frame.copy()
    work["date"] = pd.to_datetime(work["date"])
    work["month"] = work["date"].dt.to_period("M").dt.to_timestamp()
    return work.groupby("month", as_index=False)["amount"].sum().sort_values("month")


def group_sum(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    return (
        frame.groupby(column, as_index=False)["amount"]
        .sum()
        .sort_values("amount", ascending=False)
    )
