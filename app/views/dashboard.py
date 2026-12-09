"""Painel de despesas."""

from __future__ import annotations

import streamlit as st
from components import charts, filters, kpis
from services.databricks_client import (
    identity,
    load_model_status,
    load_predictions,
    load_transactions,
)
from services.queries import apply_filters, group_sum, latest_forecasts
from theme import apply, brl, identity_badge

apply("Finance Insights", "Despesas por departamento e categoria, com previsão do próximo mês.")
who = identity()
identity_badge(who.user, who.mode, who.label)

try:
    with st.spinner("Carregando despesas…"):
        transactions = load_transactions()
        predictions = load_predictions()
        try:
            model_status = load_model_status()
        except Exception:
            model_status = None
except Exception as exc:
    st.error(
        "Não foi possível carregar os dados. Verifique se você tem acesso às tabelas de "
        f"finanças no Unity Catalog.\n\nDetalhe: {type(exc).__name__}: {exc.__cause__ or exc}"
    )
    st.stop()

if transactions.empty:
    st.info(
        "Nenhuma transação visível para você. Se o pipeline ainda não rodou, execute o job "
        "`finance-monthly-pipeline`; se rodou, peça acesso ao seu departamento em `user_access`."
    )
    st.stop()

# frescor e procedência dos números
last_date = transactions["date"].max()
fresh = [f"Dados até {last_date:%d/%m/%Y}" if hasattr(last_date, "strftime") else f"Dados até {last_date}"]
if model_status is not None and not model_status.empty:
    m = model_status.iloc[0]
    if m.get("baseline_mae") is not None and m["baseline_mae"] == m["baseline_mae"]:
        fresh.append(
            f"último treino v{m['model_version']}: erro médio {brl(float(m['mae']), 0)} "
            f"(ingênuo {brl(float(m['baseline_mae']), 0)})"
        )
fresh.append("atualiza a cada 10 min")
st.markdown(f'<p class="fi-fresh">{" · ".join(fresh)}</p>', unsafe_allow_html=True)

selected = filters.render(transactions)
filtered = apply_filters(transactions, **selected)
filtered_pred = latest_forecasts(predictions)
if selected["departments"] and not filtered_pred.empty:
    filtered_pred = filtered_pred.loc[filtered_pred["department"].isin(selected["departments"])]
if selected["categories"] and not filtered_pred.empty:
    filtered_pred = filtered_pred.loc[filtered_pred["category"].isin(selected["categories"])]

if filtered.empty:
    st.info("Nenhuma despesa com esses filtros. Amplie o período ou remova filtros.")
    st.stop()

kpis.render(filtered, filtered_pred)
charts.render(filtered, filtered_pred)

money = st.column_config.NumberColumn("Total (R$)", format="R$ %.2f")
c1, c2 = st.columns(2)
with c1:
    st.subheader("Principais categorias")
    st.dataframe(
        group_sum(filtered, "category").head(8),
        use_container_width=True,
        hide_index=True,
        column_config={"category": "Categoria", "amount": money},
    )
with c2:
    st.subheader("Principais departamentos")
    st.dataframe(
        group_sum(filtered, "department").head(8),
        use_container_width=True,
        hide_index=True,
        column_config={"department": "Departamento", "amount": money},
    )
