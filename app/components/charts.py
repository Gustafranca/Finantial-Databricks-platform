from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from services.queries import group_sum, monthly_totals


def render(transactions: pd.DataFrame, predictions: pd.DataFrame) -> None:
    if transactions.empty:
        st.info("Sem transações para o filtro atual.")
        return

    monthly = monthly_totals(transactions)
    fig_evo = px.line(monthly, x="month", y="amount", markers=True, title="Evolução mensal")
    st.plotly_chart(fig_evo, use_container_width=True)

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            px.bar(group_sum(transactions, "department"), x="department", y="amount", title="Por departamento"),
            use_container_width=True,
        )
        st.plotly_chart(
            px.bar(group_sum(transactions, "vendor").head(10), x="vendor", y="amount", title="Top fornecedores"),
            use_container_width=True,
        )
    with c2:
        st.plotly_chart(
            px.bar(group_sum(transactions, "category"), x="category", y="amount", title="Por categoria"),
            use_container_width=True,
        )
        st.plotly_chart(
            px.histogram(transactions, x="amount", nbins=40, title="Distribuição das despesas"),
            use_container_width=True,
        )

    if not predictions.empty:
        pred_month = predictions.groupby("target_month", as_index=False)["predicted_amount"].sum()
        pred_month = pred_month.rename(columns={"predicted_amount": "amount", "target_month": "month"})
        pred_month["tipo"] = "previsto"
        actual = monthly.copy()
        actual["month"] = pd.to_datetime(actual["month"]).dt.strftime("%Y-%m")
        actual["tipo"] = "realizado"
        compare = pd.concat([actual[["month", "amount", "tipo"]], pred_month], ignore_index=True)
        st.plotly_chart(
            px.bar(compare, x="month", y="amount", color="tipo", barmode="group", title="Previsto vs realizado"),
            use_container_width=True,
        )
