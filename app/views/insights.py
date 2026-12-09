import streamlit as st
from services.ai import monthly_insight_text
from services.databricks_client import identity, load_insights, load_predictions, load_transactions
from theme import apply, identity_badge, narrative

apply("Insights do mês", "Números calculados nas tabelas Delta. O LLM apenas redige o texto.")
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

try:
    with st.spinner("Redigindo o resumo do mês…"):
        bullets, text = monthly_insight_text(transactions, predictions)
except Exception as exc:
    st.error(f"Falha ao gerar insights: {type(exc).__name__}: {exc}")
    st.stop()

narrative(text)
st.caption("Texto gerado por IA a partir dos números abaixo — confira os valores antes de usar.")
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
    row = stored.iloc[0]
    narrative(
        "\n".join(f"- {b.strip()}" for b in str(row.get("bullets", "")).split("|") if b.strip()),
        key="fi-narrative-stored",
    )
    st.caption(f"Gerado pelo job mensal para {row.get('insight_month', '—')}.")
