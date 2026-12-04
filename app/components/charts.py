"""Gráficos do painel. Títulos dizem a mensagem; realizado e previsão têm marcas distintas
(barra sólida = realizado, barra vazada = previsão), seguindo a notação IBCS."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from services.queries import (
    department_variance,
    group_sum,
    latest_forecasts,
    month_label,
    monthly_totals,
)
from theme import brl, plotly_layout, tokens

MASKED_VENDOR = "VENDOR-****"


def _money_axis(fig, axis: str = "y"):
    getattr(fig, f"update_{axis}axes")(tickprefix="R$ ", separatethousands=True)
    return fig


def _trend_title(monthly: pd.DataFrame) -> str:
    if len(monthly) < 2:
        return "Evolução mensal das despesas"
    cur, prev = monthly.iloc[-1], monthly.iloc[-2]
    if not prev["amount"]:
        return "Evolução mensal das despesas"
    pct = (cur["amount"] - prev["amount"]) / prev["amount"] * 100
    verb = "subiram" if pct > 0 else "caíram"
    return (
        f"Despesas {verb} {abs(pct):.1f}% em {month_label(cur['month'])} "
        f"vs {month_label(prev['month'])}".replace(".", ",", 1)
    )


def trend(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    t = tokens()
    monthly = monthly_totals(transactions)
    monthly["key"] = pd.to_datetime(monthly["month"]).dt.strftime("%Y-%m")
    fig = go.Figure()
    fig.add_bar(
        x=monthly["key"],
        y=monthly["amount"],
        name="Realizado",
        marker_color=t["actual"],
        hovertemplate="%{x}<br>Realizado: R$ %{y:,.0f}<extra></extra>",
    )
    forecasts = latest_forecasts(predictions)
    if not forecasts.empty:
        by_month = forecasts.groupby("target_month", as_index=False)["predicted_amount"].sum()
        past = by_month.loc[by_month["target_month"].isin(monthly["key"])]
        future = by_month.loc[by_month["target_month"] > monthly["key"].max()]
        if not future.empty:
            fig.add_bar(
                x=future["target_month"],
                y=future["predicted_amount"],
                name="Previsão",
                marker=dict(color="rgba(0,0,0,0)", line=dict(color=t["predicted"], width=2)),
                marker_pattern_shape="/",
                marker_pattern_fgcolor=t["predicted"],
                hovertemplate="%{x}<br>Previsão: R$ %{y:,.0f}<extra></extra>",
            )
        if not past.empty:
            fig.add_scatter(
                x=past["target_month"],
                y=past["predicted_amount"],
                name="Previsto na época",
                mode="markers",
                marker=dict(symbol="line-ew", size=22, line=dict(width=3, color=t["predicted"])),
                hovertemplate="%{x}<br>Previsto: R$ %{y:,.0f}<extra></extra>",
            )
    fig.update_layout(title=_trend_title(monthly), barmode="overlay", bargap=0.25, height=380)
    labels = sorted(set(monthly["key"]) | set(fig.data[-1].x if len(fig.data) > 1 else []))
    fig.update_xaxes(
        type="category",
        tickangle=-45,
        tickmode="array",
        tickvals=labels,
        ticktext=[month_label(f"{k}-01").replace("/20", "/") for k in labels],
    )
    st.plotly_chart(_money_axis(plotly_layout(fig, t)), use_container_width=True)
    st.caption("Barra sólida = realizado · barra hachurada = previsão do modelo · traço = o que tinha sido previsto para aquele mês.")


def variance(transactions: pd.DataFrame, column: str, label: str) -> None:
    t = tokens()
    frame = department_variance(transactions, column)
    if frame.empty or frame["previous"].sum() == 0:
        st.info(f"Sem mês anterior para comparar por {label}.")
        return
    colors = [t["alert"] if d > 0 else t["ok"] for d in frame["delta"]]
    fig = go.Figure(
        go.Bar(
            x=frame["delta"],
            y=frame[column],
            orientation="h",
            marker_color=colors,
            customdata=frame[["current", "previous"]].to_numpy(),
            hovertemplate="%{y}<br>Δ R$ %{x:,.0f}<br>atual R$ %{customdata[0]:,.0f} · anterior R$ %{customdata[1]:,.0f}<extra></extra>",
        )
    )
    worst = frame.iloc[-1]
    title = (
        f"{worst[column]} puxou a alta (+{brl(worst['delta'], 0)})"
        if worst["delta"] > 0
        else f"Variação vs mês anterior por {label}"
    )
    fig.update_layout(title=title, height=320, showlegend=False)
    st.plotly_chart(_money_axis(plotly_layout(fig, t), "x"), use_container_width=True)


def ranking(transactions: pd.DataFrame, column: str, title: str, limit: int = 10) -> None:
    t = tokens()
    frame = group_sum(transactions, column).head(limit).iloc[::-1]
    fig = go.Figure(
        go.Bar(
            x=frame["amount"],
            y=frame[column],
            orientation="h",
            marker_color=t["primary"],
            hovertemplate="%{y}<br>R$ %{x:,.0f}<extra></extra>",
        )
    )
    fig.update_layout(title=title, height=320, showlegend=False)
    st.plotly_chart(_money_axis(plotly_layout(fig, t), "x"), use_container_width=True)


def vendors(transactions: pd.DataFrame) -> None:
    if "vendor" not in transactions or transactions["vendor"].eq(MASKED_VENDOR).all():
        st.info("Fornecedores estão mascarados para o seu perfil de acesso (Unity Catalog).")
        return
    ranking(transactions, "vendor", "Maiores fornecedores no período")


def render(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    if transactions.empty:
        st.info("Sem transações para o filtro atual. Amplie o período ou remova filtros.")
        return
    trend(transactions, predictions)
    c1, c2 = st.columns(2)
    with c1:
        variance(transactions, "department", "departamento")
        ranking(transactions, "category", "Gasto por categoria no período")
    with c2:
        variance(transactions, "category", "categoria")
        vendors(transactions)
