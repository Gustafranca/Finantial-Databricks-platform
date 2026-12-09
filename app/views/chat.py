import streamlit as st
from services.ai import answer_question
from services.databricks_client import identity, load_predictions, load_transactions
from theme import apply, identity_badge, narrative

apply(
    "Pergunte aos dados",
    "Pergunte em português. A IA consulta as despesas e responde — não é preciso saber SQL.",
)
who = identity()
identity_badge(who.user, who.mode, who.label)

try:
    with st.spinner("Carregando despesas…"):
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
NO_EXAMPLE = "— ou escolha um exemplo —"
with st.form("ask", clear_on_submit=False):
    typed = st.text_input(
        "Pergunta",
        placeholder="Ex.: Quanto o Comercial gastou com viagens em julho?",
    )
    choice = st.selectbox("Exemplos", [NO_EXAMPLE, *examples])
    submitted = st.form_submit_button("Perguntar", type="primary")
question = typed.strip() or ("" if choice == NO_EXAMPLE else choice)
if submitted and question:
    st.markdown(f"**Pergunta:** {question}")

if submitted and not question.strip():
    st.warning("Escreva uma pergunta ou escolha um exemplo.")
elif submitted:
    try:
        with st.spinner("Consultando os dados…"):
            result = answer_question(question, transactions, predictions)
    except Exception as exc:
        st.error(f"Falha ao responder: {type(exc).__name__}: {exc}")
        st.stop()
    if result.get("mode") == "blocked":
        st.warning("A consulta gerada foi bloqueada pela guarda de SQL somente leitura.")
    narrative(result["answer"])
    st.caption(
        "Resposta gerada por IA — confira os números. "
        + {
            "user": "Consulta executada com a sua identidade.",
            "app": "Consulta executada como o service principal do App.",
            "local": "Modo local, dados de exemplo.",
        }[who.mode]
    )
    if result.get("sql") or result.get("rows") is not None:
        with st.expander("Como a resposta foi calculada (SQL gerado)", expanded=bool(result.get("sql"))):
            if result.get("sql"):
                st.code(result["sql"], language="sql")
            if result.get("rows") is not None:
                st.dataframe(result["rows"].head(50), use_container_width=True, hide_index=True)
    note = result.get("note")
    if note and result.get("mode") in {"blocked", "sql_error", "dados"}:
        st.caption("Fonte: dados carregados" + (f" · {note}" if note else ""))
