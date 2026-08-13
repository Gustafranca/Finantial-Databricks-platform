from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from services.queries import group_sum, monthly_totals
from theme import plotly_layout, tokens


def render(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    if transactions.empty:
        st.info("Sem transações para o filtro atual. Ajuste o período ou os departamentos.")
        return

    t = tokens()
    monthly = monthly_totals(transactions)

    fig_evo = px.line(monthly, x="month", y="amount", markers=True, title="Evolução mensal")
    fig_evo.update_traces(line_color=t["primary"], marker_color=t["primary"])
    st.plotly_chart(plotly_layout(fig_evo, t), use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        fig_dept = px.bar(
            group_sum(transactions, "department"),
            x="department",
            y="amount",
            title="Por departamento",
            color_discrete_sequence=[t["primary"]],
        )
        st.plotly_chart(plotly_layout(fig_dept, t), use_container_width=True)
        fig_vendor = px.bar(
            group_sum(transactions, "vendor").head(10),
            x="vendor",
            y="amount",
            title="Top fornecedores",
            color_discrete_sequence=[t["brand_purple"]],
        )
        st.plotly_chart(plotly_layout(fig_vendor, t), use_container_width=True)
    with c2:
        fig_cat = px.bar(
            group_sum(transactions, "category"),
            x="category",
            y="amount",
            title="Por categoria",
            color_discrete_sequence=[t["primary"]],
        )
        st.plotly_chart(plotly_layout(fig_cat, t), use_container_width=True)
        fig_hist = px.histogram(
            transactions,
            x="amount",
            nbins=40,
            title="Distribuição das despesas",
            color_discrete_sequence=[t["brand_purple"]],
        )
        st.plotly_chart(plotly_layout(fig_hist, t), use_container_width=True)

    if not predictions.empty:
        pred_month = predictions.groupby("target_month", as_index=False)["predicted_amount"].sum()
        pred_month = pred_month.rename(columns={"predicted_amount": "amount", "target_month": "month"})
        pred_month["tipo"] = "previsto"
        actual = monthly.copy()
        actual["month"] = pd.to_datetime(actual["month"]).dt.strftime("%Y-%m")
        actual["tipo"] = "realizado"
        compare = pd.concat([actual[["month", "amount", "tipo"]], pred_month], ignore_index=True)
        fig_cmp = px.bar(
            compare,
            x="month",
            y="amount",
            color="tipo",
            barmode="group",
            title="Previsto vs realizado",
            color_discrete_map={"realizado": t["actual"], "previsto": t["predicted"]},
        )
        st.plotly_chart(plotly_layout(fig_cmp, t), use_container_width=True)
