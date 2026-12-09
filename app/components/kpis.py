"""Cards de KPI: cada número diz o período, a comparação e de onde veio."""

from __future__ import annotations

import pandas as pd
import streamlit as st
from services.queries import kpi_summary, month_label
from theme import brl, kpi_card


def _pct(value: float) -> str:
    return f"{value * 100:+.1f}%".replace(".", ",")


def render(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    k = kpi_summary(transactions, predictions)
    if not k.get("has_data"):
        return
    c1, c2, c3, c4 = st.columns(4)

    current = month_label(k["current_month"])
    if k.get("mom_pct") is not None:
        # gasto subindo é alerta; caindo é positivo
        tone = "alert" if k["mom_pct"] > 0 else "ok"
        sub = f"{_pct(k['mom_pct'])} vs {month_label(k['previous_month'])}"
    else:
        tone, sub = "", "sem mês anterior para comparar"
    kpi_card(c1, f"Gasto em {current}", brl(k["current_total"], 0), sub, tone)

    if "forecast_total" in k:
        ver = str(k.get("forecast_model") or "")
        model = f"modelo v{ver}" if ver.isdigit() else "modelo em produção"
        kpi_card(
            c2,
            f"Previsão para {month_label(k['forecast_month'])}",
            brl(k["forecast_total"], 0),
            f"{model} · {predictions['department'].nunique()} departamentos",
        )
    else:
        kpi_card(c2, "Previsão do próximo mês", "—", "rode o job mensal para gerar")

    if "gap_pct" in k:
        tone = "alert" if k["gap_pct"] > 0 else "ok"
        kpi_card(
            c3,
            f"Realizado vs previsto · {current}",
            _pct(k["gap_pct"]),
            f"previsto {brl(k['gap_predicted'], 0)}",
            tone,
        )
    else:
        kpi_card(c3, f"Realizado vs previsto · {current}", "—", "ainda não havia previsão para este mês")

    kpi_card(
        c4,
        "Acumulado no período",
        brl(k["period_total"], 0),
        f"{month_label(k['period_start'])} a {month_label(k['period_end'])}",
    )
