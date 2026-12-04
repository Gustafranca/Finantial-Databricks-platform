from __future__ import annotations

import pandas as pd
import streamlit as st


def render(transactions: pd.DataFrame) -> dict:
    departments = sorted(transactions["department"].dropna().unique().tolist()) if not transactions.empty else []
    categories = sorted(transactions["category"].dropna().unique().tolist()) if not transactions.empty else []
    vendors = sorted(transactions["vendor"].dropna().unique().tolist()) if not transactions.empty else []
    vendors = [v for v in vendors if v != "VENDOR-****"]  # coluna mascarada para o perfil

    min_date = pd.to_datetime(transactions["date"]).min() if not transactions.empty else None
    max_date = pd.to_datetime(transactions["date"]).max() if not transactions.empty else None

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        period = st.date_input("Período", value=(min_date, max_date) if min_date is not None else ())
    with c2:
        selected_dept = st.multiselect("Departamento", departments, placeholder="Escolher opções")
    with c3:
        selected_cat = st.multiselect("Categoria", categories, placeholder="Escolher opções")
    with c4:
        selected_vendor = st.multiselect(
            "Fornecedor",
            vendors,
            placeholder="Escolher opções" if vendors else "Mascarado para o seu perfil",
            disabled=not vendors,
        )

    start = end = None
    if isinstance(period, (list, tuple)) and len(period) == 2:
        start, end = period
    return {
        "departments": selected_dept,
        "categories": selected_cat,
        "vendors": selected_vendor,
        "start": start,
        "end": end,
    }
