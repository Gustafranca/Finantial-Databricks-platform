import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ai import answer_question
from services.databricks_client import load_predictions, load_transactions
from theme import LOGO_COLOR, apply

st.set_page_config(
    page_title="Pergunte aos dados",
    layout="wide",
    page_icon=str(LOGO_COLOR) if LOGO_COLOR.exists() else None,
)
apply(
    "Pergunte aos dados",
    "Pergunte em português. A IA consulta as despesas e responde — não é preciso saber SQL.",
)

try:
    transactions = load_transactions()
    predictions = load_predictions()
except Exception as exc:
    st.error(f"Falha ao carregar dados: {type(exc).__name__}: {exc}")
    st.stop()

if transactions.empty:
    st.warning("Sem dados. Execute o gerador e a ingestão.")
    st.stop()

examples = [
    "Qual departamento mais aumentou suas despesas?",
    "Qual categoria apresentou maior crescimento?",
    "Compare TI e RH.",
    "Qual foi a diferença entre o previsto e o realizado?",
    "Quais despesas estão fora do padrão?",
    "Por que as despesas aumentaram este mês?",
    "Quais foram os maiores fornecedores do mês?",
]
st.caption("Exemplos: " + " · ".join(examples))

question = st.text_input("Pergunta")
if st.button("Perguntar") and question.strip():
    try:
        result = answer_question(question, transactions, predictions)
    except Exception as exc:
        st.error(f"Falha ao responder: {type(exc).__name__}: {exc}")
        st.stop()
    st.markdown(f'<div class="fi-narrative">{result["answer"]}</div>', unsafe_allow_html=True)
    if result.get("sql") or result.get("rows") is not None:
        with st.expander("Como a consulta foi feita", expanded=False):
            if result.get("sql"):
                st.code(result["sql"], language="sql")
            if result.get("rows") is not None:
                st.dataframe(result["rows"].head(50), use_container_width=True, hide_index=True)
    note = result.get("note")
    if note and result.get("mode") in {"blocked", "sql_error", "dados"}:
        st.caption(f"Fonte: dados carregados" + (f" · {note}" if note else ""))
