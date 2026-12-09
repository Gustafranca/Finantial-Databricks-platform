"""Databricks App — Finance Insights. Identidade via Databricks/Entra ID."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

st.set_page_config(
    page_title="Finance Insights",
    layout="wide",
    page_icon=str(ROOT / "static" / "logo-color.png"),
)

pages = [
    st.Page(ROOT / "views" / "dashboard.py", title="Painel", icon=":material/monitoring:", default=True),
    st.Page(ROOT / "views" / "insights.py", title="Insights do mês", icon=":material/lightbulb:"),
    st.Page(ROOT / "views" / "chat.py", title="Pergunte aos dados", icon=":material/forum:"),
]
st.navigation(pages).run()
