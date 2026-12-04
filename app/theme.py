"""Identidade visual Stefanini Manufacturing — tema light."""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

STATIC = Path(__file__).resolve().parent / "static"
LOGO_COLOR = STATIC / "logo-color.png"
LOGO_WHITE = STATIC / "logo-white.png"

TOKENS = {
    "bg": "#F6F4FB",
    "surface": "#FFFFFF",
    "surface_2": "#EEEAF8",
    "text": "#041E41",
    "text_2": "#3D4A63",
    "border": "#D9D2EC",
    "primary": "#4C13A2",
    "primary_hover": "#6A44C8",
    "brand_purple": "#6A44C8",
    "brand_navy": "#111B3E",
    "ok": "#14804F",  # contraste AA (4.5:1) sobre branco
    "warn": "#EF9F27",
    "alert": "#C2410C",  # contraste AA (4.5:1) sobre branco
    "actual": "#041E41",
    "predicted": "#6A44C8",
}


def brl(value: float, decimals: int = 2) -> str:
    formatted = f"{value:,.{decimals}f}"
    return "R$ " + formatted.replace(",", "X").replace(".", ",").replace("X", ".")


def tokens() -> dict[str, str]:
    return TOKENS


def apply(title: str, caption: str | None = None) -> dict[str, str]:
    t = TOKENS
    st.markdown(_css(t), unsafe_allow_html=True)
    _header(title, caption)
    return t


def plotly_layout(fig, t: dict[str, str] | None = None):
    palette = t or TOKENS
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=palette["text"], family="Inter, Montserrat, sans-serif"),
        title_font=dict(color=palette["text"], family="Montserrat, Inter, sans-serif"),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color=palette["text_2"])),
        margin=dict(l=16, r=16, t=48, b=16),
        colorway=[palette["primary"], palette["actual"], palette["brand_purple"], palette["warn"]],
    )
    fig.update_xaxes(gridcolor=palette["border"], linecolor=palette["border"], tickfont=dict(color=palette["text_2"]))
    fig.update_yaxes(gridcolor=palette["border"], linecolor=palette["border"], tickfont=dict(color=palette["text_2"]))
    return fig


def kpi_card(col, label: str, value: str, sub: str = "", tone: str = "") -> None:
    """Card de KPI: rótulo com período, valor, linha de comparação. Texto sempre escapado.

    tone: "alert" (gasto subiu), "ok" (gasto caiu) ou "" (neutro).
    """
    tone_cls = {"alert": "delta-alert", "ok": "delta-ok"}.get(tone, "sub")
    col.markdown(
        f'<div class="fi-card" role="group" aria-label="{escape(label)}">'
        f'<div class="lbl">{escape(label)}</div>'
        f'<div class="val">{escape(value)}</div>'
        f'<div class="{tone_cls}">{escape(sub)}</div></div>',
        unsafe_allow_html=True,
    )


def narrative(text: str, key: str = "fi-narrative") -> None:
    """Texto gerado (LLM ou tabela) renderizado como markdown, nunca como HTML cru."""
    try:
        box = st.container(border=True, key=key)
    except TypeError:  # Streamlit < 1.40 não aceita key; perde só o estilo da borda
        box = st.container(border=True)
    with box:
        st.markdown(text)


def identity_badge(user: str, mode: str, label: str) -> None:
    tone = {"user": "ok", "app": "warn", "local": "muted"}.get(mode, "muted")
    st.markdown(
        f'<div class="fi-badges"><span class="fi-badge fi-badge-{tone}">{escape(user)}</span>'
        f'<span class="fi-badge-note">{escape(label)}</span></div>',
        unsafe_allow_html=True,
    )


def _header(title: str, caption: str | None) -> None:
    logo = LOGO_COLOR if LOGO_COLOR.exists() else LOGO_WHITE
    left, mid = st.columns([1.6, 5.4], vertical_alignment="center")
    with left:
        if logo.exists():
            st.image(str(logo), width=200)
    with mid:
        st.markdown(f'<h1 class="fi-title">{escape(title)}</h1>', unsafe_allow_html=True)
        if caption:
            st.markdown(f'<p class="fi-caption">{escape(caption)}</p>', unsafe_allow_html=True)


def _css(t: dict[str, str]) -> str:
    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Montserrat:wght@600;700&display=swap');

html, body, [data-testid="stAppViewContainer"], .stApp {{
  background-color: {t["bg"]} !important;
  color: {t["text"]} !important;
  font-family: Inter, system-ui, sans-serif !important;
}}
[data-testid="stHeader"],
header[data-testid="stHeader"] {{
  background: {t["bg"]} !important;
  background-image: none !important;
}}
[data-testid="stDecoration"] {{
  background: {t["bg"]} !important;
  background-image: none !important;
}}
[data-testid="stToolbar"] {{
  background: transparent !important;
}}
[data-testid="stSidebar"] {{
  background-color: {t["brand_navy"]} !important;
  border-right: 0;
}}
[data-testid="stSidebar"] * {{
  color: #FFFFFF !important;
}}
[data-testid="stSidebarNav"] a {{
  border-radius: 8px;
}}
[data-testid="stSidebarNav"] a:hover,
[data-testid="stSidebarNav"] a[aria-current="page"] {{
  background: #0A2B55 !important;
}}
.block-container {{
  padding-top: 1.2rem;
}}
.fi-title {{
  font-family: Montserrat, Inter, sans-serif;
  font-weight: 700;
  font-size: 1.7rem;
  margin: 0;
  color: {t["text"]};
}}
.fi-caption {{
  margin: 0.15rem 0 0 0;
  color: {t["text_2"]};
  font-size: 0.9rem;
}}
.fi-header-slash {{
  height: 6px;
  margin: 0 0 1rem 0;
  background: linear-gradient(90deg, {t["brand_purple"]} 0 18%, transparent 18%);
  clip-path: polygon(0 0, 17% 0, 20% 100%, 0 100%);
}}
.fi-card {{
  background: {t["surface"]};
  border: 1px solid {t["border"]};
  border-radius: 8px;
  padding: 0.9rem 1rem;
  min-height: 124px;
}}
.fi-card .lbl {{
  color: {t["text_2"]};
  font-size: 0.8rem;
  margin-bottom: 0.35rem;
}}
.fi-card .val {{
  font-family: Montserrat, Inter, sans-serif;
  font-weight: 700;
  font-size: 1.25rem;
  color: {t["text"]};
}}
.fi-card .delta-ok {{ color: {t["ok"]}; font-size: 0.8rem; font-weight: 600; }}
.fi-card .delta-alert {{ color: {t["alert"]}; font-size: 0.8rem; font-weight: 600; }}
.fi-card .sub {{ color: {t["text_2"]}; font-size: 0.8rem; }}
.st-key-fi-narrative, [class*="st-key-fi-narrative"] {{
  background: {t["surface"]};
  border-left: 4px solid {t["primary"]} !important;
  border-radius: 8px;
}}
.fi-badges {{ display: flex; gap: 0.5rem; align-items: center; flex-wrap: wrap; margin: 0.2rem 0 0.6rem; }}
.fi-badge {{ font-size: 0.78rem; padding: 0.15rem 0.55rem; border-radius: 999px; border: 1px solid {t["border"]}; }}
.fi-badge-ok {{ background: #E6F5EE; color: #11603F; border-color: #BFE3D1; }}
.fi-badge-warn {{ background: #FDF1DE; color: #7A4A06; border-color: #F3D3A0; }}
.fi-badge-muted {{ background: {t["surface_2"]}; color: {t["text_2"]}; }}
.fi-badge-note {{ font-size: 0.78rem; color: {t["text_2"]}; }}
p.fi-fresh {{ font-size: 0.8rem !important; color: {t["text_2"]} !important; margin: -0.2rem 0 0.8rem; }}
.fi-narrative {{
  background: {t["surface"]};
  border: 1px solid {t["border"]};
  border-left: 4px solid {t["primary"]};
  border-radius: 8px;
  padding: 1rem 1.1rem;
  color: {t["text"]};
}}
h1, h2, h3, h4, p, label, .stMarkdown, .stText {{
  color: {t["text"]} !important;
}}
[data-testid="stMetric"] {{
  background: {t["surface"]};
  border: 1px solid {t["border"]};
  border-radius: 8px;
  padding: 0.6rem 0.8rem;
}}
.stButton > button, .stFormSubmitButton > button {{
  background: {t["primary"]} !important;
  color: #FFFFFF !important;
  border: 0 !important;
  border-radius: 8px !important;
}}
.stButton > button:hover, .stFormSubmitButton > button:hover {{
  background: {t["primary_hover"]} !important;
}}
[data-testid="stTextInput"] input,
[data-testid="stDateInput"] input {{
  background-color: {t["surface"]} !important;
  color: {t["text"]} !important;
  border-color: {t["border"]} !important;
  border-radius: 8px !important;
}}
[data-testid="stMultiSelect"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] [data-baseweb="select"] > div {{
  background-color: {t["surface"]} !important;
  border-color: {t["border"]} !important;
  border-radius: 8px !important;
}}
[data-testid="stMultiSelect"] input,
[data-testid="stMultiSelect"] span,
[data-testid="stSelectbox"] input,
[data-testid="stSelectbox"] span {{
  color: {t["text_2"]} !important;
}}
[data-testid="stMultiSelect"] svg,
[data-testid="stSelectbox"] svg,
[data-testid="stDateInput"] svg {{
  fill: {t["text_2"]} !important;
  color: {t["text_2"]} !important;
  stroke: {t["text_2"]} !important;
  opacity: 1 !important;
}}
[data-testid="stDataFrame"] {{
  border: 1px solid {t["border"]};
  border-radius: 8px;
}}
pre, code, [data-testid="stCode"] {{
  border-left: 3px solid {t["brand_purple"]} !important;
  background: {t["surface"]} !important;
  color: {t["text"]} !important;
  border-radius: 8px !important;
}}
hr {{
  border-color: {t["border"]} !important;
}}
footer {{ visibility: hidden; }}
</style>
<div class="fi-header-slash"></div>
"""
