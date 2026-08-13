# Identidade visual — Finance Insights | Stefanini Manufacturing

Este documento substitui o rascunho DEX (vermelho, orçamento, Ciutadella). A marca deste app é **Stefanini Manufacturing**. O produto continua sendo o dashboard de despesas (Delta + XGBoost + IA somente leitura) — sem telas de orçamento.

Cores extraídas das artes oficiais em `assets/` (LinkedIn banner, logo color, fundo Teams, banner MKT, logo branco).

---

## Marca

| Elemento | Valor |
|---|---|
| Empresa | stefanini *(sempre minúsculo no wordmark)* |
| Unidade | manufacturing *(minúsculo, peso mais leve)* |
| Produto no app | Finance Insights |
| Ícone | quatro faixas curvas (globo / sinal) |

**Arquivos de marca (copiar para `app/static/` na implementação):**

| Arquivo | Uso |
|---|---|
| `MANUFACTURING_logo_White_25-*.png` | header do tema dark, favicon em fundo escuro |
| `MANUFACTURING_logo_25-*.png` | header do tema light (navy + roxo) |
| `Fundo_Teams_HD-01-*.png` | referência de fundo navy + swirl roxo (não usar a arte inteira como wallpaper do dashboard) |
| `Linkedin_1-*.png` | referência de recortes diagonais roxos |
| `9bad3148-*.png` | referência de banner / hero pontual (ex.: empty state), não como fundo de páginas de dados |

---

## Paleta (tokens)

Amostras reais: navy `#041E41`, wordmark `#111B3E`, roxo geométrico `#4C13A2`, swirl `#6A44C8`, wordmark manufacturing `#410284`, banner MKT `#370190`.

### Tema Dark (padrão) — "Manufacturing Navy"

A UI do app é **somente light**. Dark foi descartado após validação visual.

| Token | Hex | Uso |
|---|---|---|
| `--bg` | `#041E41` | fundo da página |
| `--surface` | `#0A2B55` | cards, tabelas, métricas |
| `--surface-2` | `#0E3568` | hover / inputs |
| `--text` | `#FFFFFF` | títulos e valores |
| `--text-2` | `#B8C4D6` | captions, eixos |
| `--border` | `#1A3F6E` | bordas |
| `--primary` | `#6A44C8` | botões, links, foco |
| `--primary-hover` | `#7B56D6` | hover de ação |
| `--brand-purple` | `#4C13A2` | recortes, barra ativa, gráficos |
| `--brand-navy` | `#041E41` | header sólido |

### Tema Light — "Manufacturing White"

| Token | Hex | Uso |
|---|---|---|
| `--bg` | `#F6F4FB` | fundo (lilás muito baixo, não cinza neutro) |
| `--surface` | `#FFFFFF` | cards |
| `--surface-2` | `#EEEAF8` | hover / inputs |
| `--text` | `#041E41` | títulos |
| `--text-2` | `#3D4A63` | secundário |
| `--border` | `#D9D2EC` | bordas |
| `--primary` | `#4C13A2` | ações |
| `--primary-hover` | `#6A44C8` | hover |
| `--brand-purple` | `#6A44C8` | destaques / charts |
| `--brand-navy` | `#111B3E` | wordmark / header |

### Status (iguais nos dois temas; só ajustar luminosidade se o contraste falhar)

| Status | Hex | Uso neste app |
|---|---|---|
| Neutro / ok | `#1E9E6A` | variação MoM negativa (queda de despesa) |
| Atenção | `#EF9F27` | gap previsto vs realizado moderado |
| Alerta | `#E05B2B` | anomalia / z-score alto |
| Destaque de marca | `#6A44C8` | seleção, série “previsto” |

Não usar vermelho `#ED1C24` (DEX). Roxo é o acento de marca.

---

## Tipografia e forma

- **Títulos e wordmark:** sans-serif geométrica bold, preferência **Montserrat** (próxima do wordmark stefanini). Fallback: Inter, system-ui.
- **Corpo:** Inter / system-ui. Streamlit no Databricks Apps não garante webfont custom; se Montserrat não carregar, Inter.
- Wordmark da empresa em **minúsculas**. UI do produto (menus, KPIs, tabelas) em português com capitalização normal — não forçar lowercase em labels de dados.
- Cards: radius **8px**. Sem sombras pesadas; elevação por contraste de superfície.
- Recorte diagonal (slash ~60°) só no **header** e em empty states — não em tabelas.
- Sem emojis decorativos. Ícones de linha simples ok.
- Valores em Real, pt-BR: `R$ 1.234,56`.

---

## Layout do app (escopo real)

Páginas atuais: Dashboard (`app.py`), Insights (`pages/1_Insights.py`), Pergunte aos dados (`pages/2_AI_Chat.py`).

### Header (todas as páginas)

1. Logo Stefanini Manufacturing à esquerda (branco no dark, colorido no light).
2. Título do produto: **Finance Insights**.
3. Caption: usuário + modo (local / Databricks).
4. Sem toggle de tema.

### Dashboard

- KPIs em cards `--surface` (não o `st.metric` cru sem tema).
- Gráficos Plotly com paleta: realizado `#041E41` / `#6A44C8` no light; previsto `#6A44C8` / `#B8C4D6`; fundo transparente para herdar `--bg`.
- Tabelas Streamlit com CSS de header navy e seleção roxa.

### Insights e AI Chat

- Mesmo header/tema.
- Blocos de narrativa em card; SQL em code block com borda `--brand-purple`.
- Empty / erro: mensagem + CTA (“Rodar ingestão”, “Ajustar filtro”) — sem inventar seed de orçamento.

---

## Regras não-negociáveis

- Light é o único tema da App.
- Roxo é acento (botão, link, série prevista, recorte). **Não** pintar a página inteira de `#370190`.
- Navy `#041E41` é o fundo dark, não preto puro `#000000` (preto só no arquivo do logo invertido).
- Não reintroduzir identidade DEX: vermelho, Ciutadella, TT Firs Neue, “redline” vermelha, centros de custo/orçamento 2026.
- Não enviar dataset bruto ao LLM (já é regra do produto).
- Identidade visual **não** altera RLS, SQL guard nem auth Entra ID.

---

## Implementação (depois deste plano aprovado)

Ordem sugerida — só executar quando você confirmar:

1. Copiar logos para `app/static/` (nomes estáveis: `logo-white.png`, `logo-color.png`).
2. Criar `app/theme.py`: tokens, CSS (`st.markdown`), toggle, injeção no início de cada página.
3. Atualizar `.streamlit/config.toml` (primaryColor, background, font) para o default dark.
4. Aplicar tema em `app.py`, `pages/1_Insights.py`, `pages/2_AI_Chat.py`.
5. Recolorir Plotly em `components/charts.py` e cards de KPI em `components/kpis.py`.
6. Validar local (`FINANCE_LOCAL_MODE=true`) nos dois temas; depois redeploy da App.

Fora de escopo desta identidade: novos módulos, seed de orçamento, troca de stack (React).
