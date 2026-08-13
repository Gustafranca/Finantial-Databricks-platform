import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.ai import answer_question
from services.databricks_client import load_predictions, load_transactions

st.set_page_config(page_title="Pergunte aos dados", layout="wide")
st.title("Pergunte aos dados")
st.caption("A IA gera SQL somente de leitura. DROP/DELETE/UPDATE/INSERT/ALTER/TRUNCATE são bloqueados.")

try:
    transactions = load_transactions()
    predictions = load_predictions()
except Exception as exc:
    st.error(f"Falha ao carregar dados: {type(exc).__name__}: {exc}")
    st.stop()

examples = [
    "Qual departamento mais aumentou suas despesas?",
    "Qual categoria apresentou maior crescimento?",
    "Compare TI e RH.",
    "Qual foi a diferença entre o previsto e o realizado?",
    "Quais despesas estão fora do padrão?",
    "Por que as despesas aumentaram este mês?",
]
st.write("Exemplos:")
st.write(" · ".join(examples))

question = st.text_input("Pergunta")
if st.button("Perguntar") and question.strip():
    try:
        result = answer_question(question, transactions, predictions)
    except Exception as exc:
        st.error(f"Falha ao responder: {type(exc).__name__}: {exc}")
        st.stop()
    st.markdown(result["answer"])
    if result.get("sql"):
        st.code(result["sql"], language="sql")
    if result.get("rows") is not None:
        st.dataframe(result["rows"].head(50), use_container_width=True, hide_index=True)
    st.caption(f"modo: {result['mode']}")
