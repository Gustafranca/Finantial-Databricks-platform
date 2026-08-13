"""Feature engineering temporal por departamento + categoria. Sem data leakage."""

from __future__ import annotations

import pandas as pd

from finance_platform.schema import coerce_transactions


FEATURE_COLUMNS = [
    "year",
    "month",
    "quarter",
    "department",
    "category",
    "amount",
    "previous_month_spending",
    "previous_year_spending",
    "rolling_average_3",
    "rolling_average_6",
    "historical_spending",
]


def to_month_start(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series).dt.to_period("M").dt.to_timestamp()


def aggregate_monthly(transactions: pd.DataFrame) -> pd.DataFrame:
    frame = coerce_transactions(transactions)
    frame = frame.dropna(subset=["date", "amount", "department", "category"])
    frame["month_start"] = to_month_start(frame["date"])
    monthly = (
        frame.groupby(["month_start", "department", "category"], as_index=False)["amount"]
        .sum()
        .sort_values(["department", "category", "month_start"])
        .reset_index(drop=True)
    )
    return monthly


def add_calendar_features(monthly: pd.DataFrame) -> pd.DataFrame:
    out = monthly.copy()
    out["year"] = out["month_start"].dt.year
    out["month"] = out["month_start"].dt.month
    out["quarter"] = out["month_start"].dt.quarter
    return out


def add_lag_features(monthly: pd.DataFrame) -> pd.DataFrame:
    """Lags e rolling usam somente histórico passado (shift + rolling sobre passado)."""
    out = monthly.copy()
    grouped = out.groupby(["department", "category"], group_keys=False)
    out["previous_month_spending"] = grouped["amount"].shift(1)
    out["previous_year_spending"] = grouped["amount"].shift(12)
    past = grouped["amount"].shift(1)
    out["rolling_average_3"] = past.groupby([out["department"], out["category"]]).transform(
        lambda s: s.rolling(3, min_periods=1).mean()
    )
    out["rolling_average_6"] = past.groupby([out["department"], out["category"]]).transform(
        lambda s: s.rolling(6, min_periods=1).mean()
    )
    out["historical_spending"] = past.groupby([out["department"], out["category"]]).transform(
        lambda s: s.expanding(min_periods=1).mean()
    )
    return out


def build_monthly_features(transactions: pd.DataFrame) -> pd.DataFrame:
    monthly = aggregate_monthly(transactions)
    monthly = add_calendar_features(monthly)
    monthly = add_lag_features(monthly)
    return monthly


def temporal_split(
    features: pd.DataFrame,
    validation_months: int = 3,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Últimos N meses = validação. Nunca embaralha o tempo."""
    if features.empty:
        return features.copy(), features.copy()
    months = sorted(features["month_start"].unique())
    if len(months) <= validation_months:
        raise ValueError("histórico insuficiente para split temporal")
    cutoff = months[-validation_months]
    train = features.loc[features["month_start"] < cutoff].copy()
    valid = features.loc[features["month_start"] >= cutoff].copy()
    return train, valid


def model_matrix(features: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    usable = features.dropna(subset=["previous_month_spending", "amount"]).copy()
    X = usable[
        [
            "year",
            "month",
            "quarter",
            "previous_month_spending",
            "previous_year_spending",
            "rolling_average_3",
            "rolling_average_6",
            "historical_spending",
            "department",
            "category",
        ]
    ].copy()
    X["previous_year_spending"] = X["previous_year_spending"].fillna(X["historical_spending"])
    y = usable["amount"].astype(float)
    return X, y
