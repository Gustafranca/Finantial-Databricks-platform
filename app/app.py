"""Databricks App — dashboard de despesas. Identidade via Databricks/Entra ID."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from components import charts, filters, kpis
from services.databricks_client import current_user, load_predictions, load_transactions, local_mode
from services.queries import apply_filters, group_sum
from theme import LOGO_COLOR, apply

st.set_page_config(
    page_title="Finance Insights",
    layout="wide",
    page_icon=str(LOGO_COLOR) if LOGO_COLOR.exists() else None,
)
apply(
    "Finance Insights",
    f"Usuário: {current_user()} · "
    f"{'modo local' if local_mode() else 'Databricks · permissões do Unity Catalog'}",
)

try:
    transactions = load_transactions()
    predictions = load_predictions()
except Exception as exc:
    detail = str(exc.__cause__ or exc)
    st.error(f"Falha ao carregar dados: {type(exc).__name__}: {detail}")
    st.stop()

if transactions.empty:
    st.warning("Nenhuma transação disponível. Execute o gerador e a ingestão.")
    st.stop()

selected = filters.render(transactions)
filtered = apply_filters(transactions, **selected)
filtered_pred = predictions
if selected["departments"] and not predictions.empty:
    filtered_pred = predictions.loc[predictions["department"].isin(selected["departments"])]
if selected["categories"] and not filtered_pred.empty:
    filtered_pred = filtered_pred.loc[filtered_pred["category"].isin(selected["categories"])]

kpis.render(filtered, filtered_pred)
charts.render(filtered, filtered_pred)

c1, c2 = st.columns(2)
with c1:
    st.subheader("Principais categorias")
    st.dataframe(group_sum(filtered, "category").head(8), use_container_width=True, hide_index=True)
with c2:
    st.subheader("Principais departamentos")
    st.dataframe(group_sum(filtered, "department").head(8), use_container_width=True, hide_index=True)
