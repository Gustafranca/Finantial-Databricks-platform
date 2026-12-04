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


SERIES_KEYS = ["department", "category"]


def aggregate_monthly(transactions: pd.DataFrame) -> pd.DataFrame:
    """Soma mensal por departamento + categoria, com calendário completo (meses sem gasto = 0)."""
    frame = coerce_transactions(transactions)
    frame = frame.dropna(subset=["date", "amount", "department", "category"])
    frame["month_start"] = to_month_start(frame["date"])
    monthly = frame.groupby(["month_start", *SERIES_KEYS], as_index=False)["amount"].sum()
    return complete_calendar(monthly)


def complete_calendar(monthly: pd.DataFrame, until: pd.Timestamp | None = None) -> pd.DataFrame:
    """Garante uma linha por mês para cada série, do primeiro mês observado até `until`.

    Sem isso, shift(1) significaria "linha anterior" e não "mês anterior": uma série sem
    gasto em março teria fevereiro como "mês anterior" de abril.
    """
    columns = ["month_start", *SERIES_KEYS, "amount"]
    if monthly.empty:
        return pd.DataFrame(columns=columns)
    work = monthly[columns].copy()
    work["month_start"] = pd.to_datetime(work["month_start"]).dt.to_period("M").dt.to_timestamp()
    work = work.groupby(["month_start", *SERIES_KEYS], as_index=False)["amount"].sum()
    last = pd.Timestamp(until) if until is not None else work["month_start"].max()
    parts = []
    for (dept, cat), series in work.groupby(SERIES_KEYS, sort=True):
        months = pd.date_range(series["month_start"].min(), last, freq="MS")
        filled = (
            series.set_index("month_start")["amount"]
            .reindex(months, fill_value=0.0)
            .rename_axis("month_start")
            .reset_index()
        )
        filled["department"] = dept
        filled["category"] = cat
        parts.append(filled[columns])
    return (
        pd.concat(parts, ignore_index=True)
        .sort_values([*SERIES_KEYS, "month_start"])
        .reset_index(drop=True)
    )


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


def features_from_monthly(monthly: pd.DataFrame) -> pd.DataFrame:
    """Features a partir de agregados mensais (pandas ou vindos de um GROUP BY no Spark)."""
    out = complete_calendar(monthly)
    out = add_calendar_features(out)
    return add_lag_features(out)


def build_monthly_features(transactions: pd.DataFrame) -> pd.DataFrame:
    return features_from_monthly(aggregate_monthly(transactions))


def next_month_start(monthly: pd.DataFrame) -> pd.Timestamp:
    return (pd.to_datetime(monthly["month_start"]).max() + pd.offsets.MonthBegin(1)).normalize()


def inference_features(monthly: pd.DataFrame) -> pd.DataFrame:
    """Features do mês seguinte calculadas com o MESMO código do treino.

    Acrescenta uma linha vazia (amount=NaN) no mês-alvo de cada série e roda
    add_lag_features: assim previous_month/rolling/historical usam exatamente a
    janela que o treino usou para prever um mês a partir dos anteriores.
    """
    full = complete_calendar(monthly)
    target = next_month_start(full)
    targets = full[SERIES_KEYS].drop_duplicates().assign(month_start=target, amount=float("nan"))
    extended = pd.concat([full, targets[full.columns]], ignore_index=True)
    extended = extended.sort_values([*SERIES_KEYS, "month_start"]).reset_index(drop=True)
    featured = add_lag_features(add_calendar_features(extended))
    out = featured.loc[featured["month_start"] == target].copy()
    out["previous_year_spending"] = out["previous_year_spending"].fillna(out["historical_spending"])
    return out.reset_index(drop=True)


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


# year/quarter ficam na tabela de features, mas fora do modelo: com "year" numérico o
# XGBoost aprendia "2026 = caro" a partir de poucos meses atípicos e superestimava o mês
# seguinte (viés de +R$ 200 mil/mês na validação). A tendência já vem das defasagens.
MODEL_INPUT_COLUMNS = [
    "month",
    "previous_month_spending",
    "previous_year_spending",
    "rolling_average_3",
    "rolling_average_6",
    "historical_spending",
    "department",
    "category",
]


# superconjunto enviado na inferência: versões antigas do modelo (com year/quarter)
# continuam funcionando; o MLflow descarta as colunas que a assinatura não usa
INFERENCE_COLUMNS = ["year", "quarter", *MODEL_INPUT_COLUMNS]


def model_matrix(features: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    usable = features.dropna(subset=["previous_month_spending", "amount"]).copy()
    X = usable[MODEL_INPUT_COLUMNS].copy()
    X["previous_year_spending"] = X["previous_year_spending"].fillna(X["historical_spending"])
    y = usable["amount"].astype(float)
    return X, y
