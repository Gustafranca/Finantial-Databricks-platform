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


MONTHS_PT = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def month_label(value) -> str:
    ts = pd.Timestamp(value)
    return f"{MONTHS_PT[ts.month - 1]}/{ts.year}"


def latest_forecasts(predictions: pd.DataFrame) -> pd.DataFrame:
    """Uma geração por mês-alvo (a mais recente), somada por série."""
    if predictions is None or predictions.empty:
        return pd.DataFrame(columns=["target_month", "department", "category", "predicted_amount"])
    pred = predictions.copy()
    pred["target_month"] = pred["target_month"].astype(str)
    pred["predicted_amount"] = pd.to_numeric(pred["predicted_amount"], errors="coerce")
    if "generated_at" in pred.columns:
        pred["generated_at"] = pd.to_datetime(pred["generated_at"], errors="coerce")
        newest = pred.groupby("target_month")["generated_at"].transform("max")
        pred = pred.loc[pred["generated_at"].eq(newest) | newest.isna()]
    return pred


def kpi_summary(transactions: pd.DataFrame, predictions: pd.DataFrame) -> dict:
    """Números dos cards: cada um com período e comparação explícitos."""
    out: dict = {"has_data": not transactions.empty}
    if transactions.empty:
        return out
    monthly = monthly_totals(transactions)
    current = monthly.iloc[-1]
    out["current_month"] = pd.Timestamp(current["month"])
    out["current_total"] = float(current["amount"])
    if len(monthly) > 1:
        previous = monthly.iloc[-2]
        out["previous_month"] = pd.Timestamp(previous["month"])
        prev_total = float(previous["amount"])
        out["mom_pct"] = (out["current_total"] - prev_total) / prev_total if prev_total else None
    out["period_total"] = float(monthly["amount"].sum())
    out["period_start"] = pd.Timestamp(monthly["month"].iloc[0])
    out["period_end"] = out["current_month"]

    forecasts = latest_forecasts(predictions)
    if not forecasts.empty:
        by_month = forecasts.groupby("target_month")["predicted_amount"].sum()
        current_key = out["current_month"].strftime("%Y-%m")
        future = by_month.loc[by_month.index > current_key]
        if not future.empty:
            out["forecast_month"] = pd.Timestamp(future.index[0] + "-01")
            out["forecast_total"] = float(future.iloc[0])
            versions = forecasts.loc[forecasts["target_month"] == future.index[0], "model_version"]
            out["forecast_model"] = str(versions.iloc[0]) if "model_version" in forecasts and len(versions) else None
        if current_key in by_month.index and by_month[current_key]:
            predicted = float(by_month[current_key])
            out["gap_predicted"] = predicted
            out["gap_pct"] = (out["current_total"] - predicted) / predicted
    return out


def department_variance(transactions: pd.DataFrame, column: str = "department") -> pd.DataFrame:
    """Gasto do último mês vs mês anterior, por departamento/categoria."""
    if transactions.empty:
        return pd.DataFrame(columns=[column, "current", "previous", "delta"])
    work = transactions.copy()
    work["month"] = pd.to_datetime(work["date"]).dt.to_period("M")
    months = sorted(work["month"].unique())
    current = work.loc[work["month"] == months[-1]].groupby(column)["amount"].sum()
    if len(months) > 1:
        previous = work.loc[work["month"] == months[-2]].groupby(column)["amount"].sum()
    else:
        previous = pd.Series(dtype=float)
    frame = pd.DataFrame({"current": current, "previous": previous}).fillna(0.0)
    frame["delta"] = frame["current"] - frame["previous"]
    return frame.reset_index(names=column).sort_values("delta")
