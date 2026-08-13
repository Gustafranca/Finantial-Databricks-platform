import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ai import monthly_insight_text
from services.databricks_client import load_insights, load_predictions, load_transactions
from theme import LOGO_COLOR, apply

st.set_page_config(
    page_title="Insights do mês",
    layout="wide",
    page_icon=str(LOGO_COLOR) if LOGO_COLOR.exists() else None,
)
apply("Insights do mês", "Números calculados nas tabelas Delta. O LLM apenas redige o texto.")

try:
    transactions = load_transactions()
    predictions = load_predictions()
except Exception as exc:
    st.error(f"Falha ao carregar dados: {type(exc).__name__}: {exc}")
    st.stop()

if transactions.empty:
    st.warning("Sem dados. Execute o gerador e a ingestão.")
    st.stop()

try:
    bullets, narrative = monthly_insight_text(transactions, predictions)
except Exception as exc:
    st.error(f"Falha ao gerar insights: {type(exc).__name__}: {exc}")
    st.stop()

st.markdown(f'<div class="fi-narrative">{narrative}</div>', unsafe_allow_html=True)
st.divider()
for item in bullets:
    st.markdown(f"- {item}")

try:
    stored = load_insights()
except Exception:
    stored = None
if stored is not None and not stored.empty:
    st.divider()
    st.subheader("Último insight persistido")
    st.markdown(
        f'<div class="fi-narrative">{stored.iloc[0].get("bullets", "")}</div>',
        unsafe_allow_html=True,
    )
