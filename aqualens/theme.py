"""Optional visual theme layered over the base styles (does not edit them).

Poster theme: pale aqua background, deep-navy and teal accents, wave motifs, rounded teal-outlined cards, as in FInalPresentation/Poster-2.

Two parts: this CSS overlay and `.streamlit/config.toml` ([theme] light base, teal primary colour).
To revert to the original look: set AQUALENS_THEME=classic (e.g. in .env) or delete the `apply_theme()` call near the bottom of
`aqualens/ui.py`, AND delete `.streamlit/config.toml`; then restart Streamlit. This module can then be removed.
"""
from __future__ import annotations

import os
from urllib.parse import quote

import streamlit as st

NAVY, NAVY2, TEAL, TEAL2, AQUA, BORDER = "#0a2a54", "#03355d", "#0f9b95", "#17b3ad", "#dff7fa", "#b4e8e6"

_TOP_WAVE = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 420 200' preserveAspectRatio='none'>"
    "<path d='M0 0H300C230 25 150 60 90 120C60 150 25 175 0 190Z' fill='#0a4f86' opacity='.95'/>"
    "<path d='M0 0H230C170 20 110 55 60 100C35 122 15 140 0 150Z' fill='#17b3ad' opacity='.85'/></svg>")
_BOTTOM_WAVE = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 120' preserveAspectRatio='none'>"
    "<path d='M0 50C220 10 420 10 720 45C1020 85 1220 80 1440 30V120H0Z' fill='#03355d'/>"
    "<path d='M0 62C260 20 470 25 760 62C1040 98 1240 90 1440 45' stroke='#17b3ad' stroke-width='5' fill='none' opacity='.9'/></svg>")
_SWOOSH = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 24' preserveAspectRatio='none'>"
    "<path d='M0 18C90 2 210 2 400 14C250 8 120 14 0 18Z' fill='#17b3ad'/></svg>")

POSTER_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600;700;800&display=swap');
html, body, .stApp, [data-testid="stSidebar"], button, input, textarea {{ font-family: 'Poppins', ui-sans-serif, system-ui, sans-serif !important; }}
.stApp {{ background: linear-gradient(180deg, {AQUA} 0%, #eefbfd 34%, #f3fcfd 66%, #e3f5f8 100%) !important; color: {NAVY}; }}
.stApp::before {{ content:""; position:fixed; left:0; top:0; width:340px; height:160px; background:url("data:image/svg+xml,{_TOP_WAVE}") no-repeat left top / 100% 100%; pointer-events:none; z-index:0; opacity:.9; }}
.stApp::after {{ content:""; position:fixed; left:0; right:0; bottom:0; height:62px; background:url("data:image/svg+xml,{_BOTTOM_WAVE}") no-repeat bottom / 100% 100%; pointer-events:none; z-index:0; }}
.block-container {{ position:relative; z-index:1; padding-bottom: 6rem; }}

/* headings */
h1, h2, h3, h4 {{ color:{NAVY} !important; font-weight:700 !important; letter-spacing:-.01em; }}
h3 {{ position:relative; padding-bottom:.35rem; }}
h3:after {{ content:""; display:block; width:84px; height:9px; margin-top:3px; background:url("data:image/svg+xml,{_SWOOSH}") no-repeat left / 100% 100%; }}

/* hero banner */
.hero {{ background: linear-gradient(115deg, {NAVY2} 0%, #0a5f88 52%, {TEAL2} 100%) !important; border-radius:26px !important; padding:1.5rem 2rem !important; box-shadow:0 14px 34px #03355d2e !important; position:relative; overflow:hidden; }}
.hero h1 {{ color:#fff !important; font-weight:800 !important; }}
.hero p {{ color:#d9f6f4 !important; }}
.hero:after {{ content:""; position:absolute; left:2rem; bottom:.55rem; width:190px; height:9px; background:url("data:image/svg+xml,{_SWOOSH}") no-repeat left / 100% 100%; opacity:.95; }}

/* sidebar */
[data-testid="stSidebar"] {{ background: linear-gradient(180deg, {NAVY2} 0%, {NAVY} 100%) !important; }}
[data-testid="stSidebar"] * {{ color:#e6fafa !important; }}
[data-testid="stSidebar"] h1 {{ color:#fff !important; font-weight:800 !important; }}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {{ border-color:{TEAL2} !important; }}
[data-testid="stSidebar"] [role="radiogroup"] label[data-baseweb="radio"] > div:first-child > div {{ background:{TEAL2} !important; }}

/* cards */
.quality-card, .vd, .kpi, .stbl, .chk .r, [data-testid="stMetric"], [data-testid="stVerticalBlockBorderWrapper"]:not([class*="st-key-row-"]) {{
  background: rgba(255,255,255,.92) !important; border:1.5px solid {BORDER} !important; border-radius:20px !important; box-shadow:0 10px 28px #0f9b9518 !important; }}
.kpi {{ border-top:5px solid var(--c) !important; }}
[class*="st-key-row-"] {{ border:1.5px solid {BORDER} !important; border-radius:22px !important; background:rgba(255,255,255,.94) !important; box-shadow:0 8px 22px #0f9b9516 !important; }}
[class*="st-key-row-"]:hover {{ border-color:{TEAL2} !important; box-shadow:0 12px 30px #0f9b9530 !important; }}
.ename {{ color:{NAVY} !important; font-weight:700; }}
.stbl th {{ background:#e4f6f7 !important; color:{NAVY} !important; }}
.tile {{ border-radius:20px !important; }}
.vh {{ color:{TEAL} !important; }} .vh:after {{ background:linear-gradient(90deg,{TEAL2}66,transparent) !important; }}
.nxt i {{ background:{TEAL} !important; }}
.chip {{ color:{TEAL} !important; border-color:{TEAL2}66 !important; }}
.decline {{ border-radius:20px !important; }}

/* buttons */
button[kind="primary"] {{ background:linear-gradient(120deg,{NAVY2},{TEAL}) !important; border:none !important; border-radius:99px !important; color:#fff !important; }}
button[kind="secondary"], [data-testid="stDownloadButton"] button {{ border-radius:99px !important; border:1.5px solid {TEAL2} !important; color:{NAVY} !important; background-color:rgba(255,255,255,.9) !important; font-weight:600; }}
button[kind="secondary"]:hover, [data-testid="stDownloadButton"] button:hover {{ border-color:{TEAL} !important; color:{TEAL} !important; background-color:#effbfb !important; }}
[class*="st-key-zoom-"] button {{ border-radius:16px !important; border:2px solid #fff !important; background-color:transparent !important; }}
[class*="st-key-zoom-"] button:hover {{ border-color:{TEAL2} !important; background-color:transparent !important; }}
[class*="st-key-blue-"] button[kind="secondary"], [class*="st-key-blue-"] button {{ background:linear-gradient(120deg,{TEAL},{TEAL2}) !important; border:none !important; border-radius:99px !important; color:#fff !important; font-weight:700 !important; box-shadow:0 8px 18px #0f9b9538; }}
[class*="st-key-blue-"] button[kind="secondary"]:hover {{ background:linear-gradient(120deg,#0c857f,{TEAL}) !important; color:#fff !important; }}
[class*="st-key-blue-"] button p, [class*="st-key-blue-"] button span {{ color:#fff !important; }}

/* headings and markdown use the poster typeface */
h1, h2, h3, h4, .hero *, .ename, .kn, .kv, .vpill, button {{ font-family:'Poppins', ui-sans-serif, system-ui, sans-serif !important; }}
.ename {{ font-size:.95rem !important; }}
[class*="st-key-row-"] button p {{ font-size:.82rem; }}
[data-testid="stDialog"] div[role="dialog"] {{ border-radius:24px !important; }}
[data-testid="stExpander"] details {{ background:rgba(255,255,255,.92) !important; border:1.5px solid {BORDER} !important; border-radius:18px !important; }}
[data-testid="stExpander"] summary {{ font-weight:600; }}
[data-testid="stFileUploader"] section {{ border:1.5px dashed {TEAL2} !important; border-radius:16px !important; }}

/* tabs, links, captions */
div[data-testid="stTabs"] [aria-selected="true"] {{ color:{TEAL} !important; }}
a {{ color:{TEAL} !important; }}
[data-testid="stCaptionContainer"], .muted {{ color:#4f7480 !important; }}
</style>
"""


def apply_theme() -> None:
    if os.getenv("AQUALENS_THEME", "poster").lower() == "classic":
        return
    st.markdown(POSTER_CSS, unsafe_allow_html=True)
