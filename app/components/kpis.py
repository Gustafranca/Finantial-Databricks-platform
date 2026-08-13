from __future__ import annotations

import pandas as pd
import streamlit as st

from services.queries import monthly_totals


def render(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    monthly = monthly_totals(transactions) if not transactions.empty else pd.DataFrame()
    total = float(transactions["amount"].sum()) if not transactions.empty else 0.0
    current = float(monthly["amount"].iloc[-1]) if len(monthly) else 0.0
    previous = float(monthly["amount"].iloc[-2]) if len(monthly) > 1 else 0.0
    mom = ((current - previous) / previous) if previous else 0.0
    next_pred = float(predictions["predicted_amount"].sum()) if not predictions.empty else 0.0

    actual_vs_pred = None
    if not predictions.empty and not monthly.empty:
        last_month = pd.to_datetime(monthly["month"].iloc[-1]).strftime("%Y-%m")
        matched = predictions.loc[predictions["target_month"].astype(str) == last_month]
        if not matched.empty:
            actual_vs_pred = current - float(matched["predicted_amount"].sum())

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total de despesas", f"R$ {total:,.0f}")
    c2.metric("Despesas do mês", f"R$ {current:,.0f}")
    c3.metric("Variação mensal", f"{mom*100:.1f}%")
    c4.metric("Previsão próximo mês", f"R$ {next_pred:,.0f}")
    c5.metric(
        "Previsto vs realizado",
        "—" if actual_vs_pred is None else f"R$ {actual_vs_pred:,.0f}",
    )
