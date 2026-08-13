from __future__ import annotations

import pandas as pd
import streamlit as st

from services.queries import monthly_totals
from theme import brl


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

    cards = [
        ("Total de despesas", brl(total, 0), ""),
        ("Despesas do mês", brl(current, 0), ""),
        ("Variação mensal", f"{mom * 100:+.1f}%", "delta-ok" if mom <= 0 else "delta-alert"),
        ("Previsão próximo mês", brl(next_pred, 0), ""),
        ("Previsto vs realizado", "—" if actual_vs_pred is None else brl(actual_vs_pred, 0), ""),
    ]
    for col, (label, value, cls) in zip(st.columns(5), cards):
        col.markdown(
            f'<div class="fi-card"><div class="lbl">{label}</div>'
            f'<div class="val {cls}">{value}</div></div>',
            unsafe_allow_html=True,
        )
