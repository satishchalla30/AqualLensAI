from __future__ import annotations

import base64
import html
import io
import os
import re
from datetime import datetime, time as dtime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from PIL import Image

from .agent import assess_with_agent
from .report import assessment_pdf, trends_pdf
from .theme import apply_theme
from .history import delete_entry, initialize, load_assessment, load_entries, load_entry_image, load_history, save_assessment, save_entry, seed_entries_if_empty
from .schemas import SensorInput, Sensors, WaterQualityAssessment, rating_for
from .trends import BODIES, CUE_COLUMNS, CUE_LABELS, RATING_ORDER, body_color, body_summary, generate_demo_history, merge_live, rolling_mean, trend_line
from .validation import validate_images

st.set_page_config(page_title="AquaLens AI", page_icon="💧", layout="wide", initial_sidebar_state="expanded")
initialize()


@st.cache_resource
def _start_api() -> bool:
    from .api import start_background_server
    return start_background_server() if os.getenv("AQUALENS_API_ENABLED", "1") != "0" else False


_start_api()

COLORS = {
    "Excellent": "#12A878",
    "Good": "#1B9AAA",
    "Fair": "#E5A50A",
    "Poor": "#E87924",
    "Very Poor": "#D64550",
    "Insufficient Data": "#778196",
}

st.markdown("""
<style>
.stApp { background: radial-gradient(ellipse at 15% 0%, #e8f7f5 0, #f5f8fb 44%, #f6f8fb 100%); color: #15323d; }
h1, h2, h3 { font-family: ui-sans-serif, system-ui, sans-serif; }
.block-container { padding-top: 3rem; max-width: 1440px; }
[data-testid="stDecoration"] { display: none !important; }
[data-testid="stHeader"] { background: transparent !important; }
.hero { padding: 1.25rem 1.5rem; background: linear-gradient(120deg,#083b4c,#0b6670 58%,#16a6a1); border-radius: 20px; color: white; margin-bottom: 1rem; box-shadow: 0 12px 30px #0d66701c; }
.hero p { color: #d5f0ee; margin: .2rem 0 0; }
.quality-card { background: white; border-radius: 18px; padding: 1.1rem 1.3rem; border: 1px solid #e6edf1; box-shadow: 0 8px 24px #0c34440c; }
.muted { color: #627985; font-size: .9rem; }
[data-testid="stMetric"] { background:white; border:1px solid #e6edf1; padding:16px 18px; border-radius:16px; box-shadow:0 6px 18px #0c34440b; }
.st-key-sensor-readings-preview [data-testid="stMetric"], .st-key-sensor-readings-output [data-testid="stMetric"] { padding:7px 9px; border-radius:11px; box-shadow:none; }
.st-key-sensor-readings-preview [data-testid="stMetricLabel"], .st-key-sensor-readings-output [data-testid="stMetricLabel"] { font-size:.75rem; }
.st-key-sensor-readings-preview [data-testid="stMetricValue"], .st-key-sensor-readings-output [data-testid="stMetricValue"] { font-size:1.2rem; }
div[data-testid="stTabs"] button { font-weight: 650; }
.cue-gradient { height: 9px; border-radius: 99px; background: linear-gradient(90deg, #22a86b 0%, #b6cb3e 28%, #f0bd35 52%, #ed852e 75%, #d9434f 100%); margin: .35rem 0 .2rem; }
.cue-legend { display:flex; justify-content:space-between; color:#637b86; font-size:.75rem; }
.tiles { display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin:.5rem 0 1rem; }
@media (max-width: 1000px) { .tiles { grid-template-columns:repeat(2,1fr); } }
.tile { position:relative; border-radius:16px; padding:14px 14px 12px 20px; overflow:hidden; background:color-mix(in srgb,var(--c) 9%,white); border:1px solid color-mix(in srgb,var(--c) 35%,white); }
.tile:before { content:""; position:absolute; left:0; top:0; bottom:0; width:6px; background:var(--c); }
.th { display:flex; align-items:center; gap:8px; font-weight:700; font-size:.95rem; }
.badge { width:26px; height:26px; border-radius:50%; background:var(--c); color:#fff; display:grid; place-items:center; font-size:.8rem; }
.tw { font-size:1.55rem; font-weight:800; color:var(--c); margin-top:10px; }
.ts { font-size:.75rem; color:#627985; }
.ring { position:absolute; right:12px; top:46px; width:54px; height:54px; border-radius:50%; display:grid; place-items:center; font-weight:700; font-size:.78rem; background:conic-gradient(var(--c) calc(var(--p)*1%),#dbe8ea 0); }
.ring i { width:40px; height:40px; border-radius:50%; background:#fff; display:grid; place-items:center; font-style:normal; }
.te { border-top:1px solid #0001; margin-top:12px; padding-top:8px; font-size:.84rem; }
.chip { display:inline-block; font-size:.68rem; color:#0b6670; border:1px solid #0b667044; background:#fff; border-radius:99px; padding:2px 8px; margin:6px 4px 0 0; }
.vd { background:white; border:1px solid #e6edf1; border-radius:18px; padding:1.1rem 1.3rem; box-shadow:0 8px 24px #0c34440c; }
.vpill { display:inline-block; padding:3px 14px; border-radius:99px; font-weight:800; font-size:.78rem; letter-spacing:.04em; background:color-mix(in srgb,var(--c) 18%,white); color:var(--c); border:1px solid color-mix(in srgb,var(--c) 40%,white); margin-right:6px; }
.vtext { font-size:1.05rem; line-height:1.55; margin:.7rem 0 .2rem; color:#15323d; }
.vh { display:flex; align-items:center; gap:8px; font-weight:800; color:#0b6670; font-size:.8rem; letter-spacing:.07em; text-transform:uppercase; margin:1rem 0 .5rem; }
.vh:after { content:""; flex:1; height:1px; background:linear-gradient(90deg,#0b667040,transparent); }
.drv { display:flex; gap:12px; align-items:flex-start; padding:9px 12px; border-radius:12px; margin-bottom:8px; background:color-mix(in srgb,var(--c) 8%,white); border-left:5px solid var(--c); }
.drv b { color:#15323d; } .drv span { color:#4a6672; font-size:.9rem; }
.drv .sv { flex:none; font-size:.7rem; font-weight:800; color:#fff; background:var(--c); border-radius:99px; padding:2px 9px; margin-top:2px; }
.nxt { display:flex; gap:10px; align-items:flex-start; margin:7px 0; color:#15323d; font-size:.95rem; }
.nxt i { flex:none; width:22px; height:22px; border-radius:50%; background:#0b6670; color:#fff; display:grid; place-items:center; font-size:.72rem; font-style:normal; font-weight:700; }
</style>
""", unsafe_allow_html=True)


RATING_COL = {"Very good": "#159447", "Good": "#138e9e", "Fair": "#d89a00", "Poor": "#e36b2c", "Terrible": "#c93649"}


def wqi_meter(score: int, status: str) -> go.Figure:
    status_color = {
        "Excellent": "#159447",
        "Good": "#138e9e",
        "Fair": "#d89a00",
        "Poor": "#e36b2c",
        "Very Poor": "#c93649",
        **RATING_COL,
    }.get(status, "#138e9e")
    figure = go.Figure(go.Indicator(
        mode="gauge+number",
        value=score,
        number={"suffix": "/100", "font": {"size": 42, "color": "#123848"}},
        title={"text": f"{status} water quality", "font": {"size": 18, "color": "#365b68"}},
        gauge={
            "axis": {"range": [0, 100], "tickvals": [0, 25, 50, 70, 90, 100], "tickfont": {"color": "#476977"}},
            "bar": {"color": status_color, "thickness": 0.28},
            "bgcolor": "rgba(255,255,255,.55)",
            "borderwidth": 0,
            "steps": [
                {"range": [0, 25], "color": "#f4c2c7"},
                {"range": [25, 50], "color": "#f8d3bd"},
                {"range": [50, 70], "color": "#f8e8b3"},
                {"range": [70, 90], "color": "#c2eae4"},
                {"range": [90, 100], "color": "#b9e7c2"},
            ],
            "threshold": {"line": {"color": status_color, "width": 5}, "thickness": 0.8, "value": score},
        },
    ))
    figure.update_layout(height=290, margin={"l": 28, "r": 28, "t": 55, "b": 8}, paper_bgcolor="rgba(0,0,0,0)")
    return figure


def observation_color(item: str) -> tuple[str, str]:
    """Return a visual-attention color and label, not a safety rating."""
    normalized = item.lower()
    if any(term in normalized for term in ("oil", "sheen", "chemical")):
        return "red", "Needs review"
    if any(term in normalized for term in ("mud", "sediment", "foam", "algae")):
        return "orange", "Review cue"
    if any(term in normalized for term in ("cloudy", "turbid", "debris")):
        return "orange", "Review cue"
    return "blue", "Observation"


SEV_COL = ["#12A878", "#E5A50A", "#E87924", "#D64550"]
SEV_WORD = ["Clear", "Low", "Moderate", "High"]
STATE_WORD = {"Present": "Detected", "Possible": "Possible", "Absent": "Not seen"}
CATEGORY_GLYPH = {"Solid waste": "W", "Mud / sediment": "M", "Oil / grease": "O", "Soap / foam": "S", "Algae / organic": "A", "Discolouration": "D", "Sewage-like": "X", "Chemical-suspect": "C"}
STATUS_COL = {"Excellent": "#159447", "Good": "#138e9e", "Fair": "#d89a00", "Poor": "#e36b2c", "Very Poor": "#c93649", "Insufficient Data": "#778196"}
RISK_COL = {"Low": "#12A878", "Moderate": "#E87924", "High": "#D64550"}


def presence_pct(f) -> int:
    """Likelihood (0-100) that the contamination is present: confidence when seen or possible, inverted when judged absent."""
    return 100 - f.confidence if f.state == "Absent" else f.confidence


def finding_tiles(findings) -> str:
    tiles = []
    for f in findings:
        color = SEV_COL[f.severity]
        presence = max(0, min(100, presence_pct(f)))
        sub = STATE_WORD[f.state] + (f" · ~{f.coverage_pct}% of frame" if f.coverage_pct else "")
        chips = "".join(f"<span class='chip'>{html.escape(c)}</span>" for c in (["Image"] if f.category != "Chemical-suspect" and f.state != "Absent" else []) + f.sensor_evidence)
        tiles.append(
            f"<div class='tile' style='--c:{color}'><div class='th'><span class='badge'>{CATEGORY_GLYPH.get(f.category, '?')}</span>{html.escape(f.category)}</div>"
            f"<div class='tw'>{SEV_WORD[f.severity]}</div><div class='ts'>{sub}</div>"
            f"<div class='ring' style='--p:{presence}'><i>{presence}%</i></div>"
            f"<div class='te'>{html.escape(f.evidence)}<br>{chips}</div></div>"
        )
    return "<div class='tiles'>" + "".join(tiles) + "</div>"


def render_inference(result: WaterQualityAssessment) -> None:
    inf = result.inference
    status_col = STATUS_COL.get(result.water_quality_status, "#138e9e")
    pills = f"<span class='vpill' style='--c:{status_col}'>{'NOT KNOWN' if result.water_quality_index is None else html.escape(result.water_quality_status.upper())}</span>"
    if result.risk_level:
        pills += f"<span class='vpill' style='--c:{RISK_COL[result.risk_level]}'>{result.risk_level.upper()} RISK</span>"
    drivers = "".join(
        f"<div class='drv' style='--c:{SEV_COL[d.severity]}'><span class='sv'>{SEV_WORD[d.severity]}</span><div><b>{html.escape(d.title)}</b><br><span>{html.escape(d.detail)}</span></div></div>"
        for d in inf.drivers
    ) or "<div class='muted'>No distinct drivers identified.</div>"
    steps = "".join(f"<div class='nxt'><i>{i}</i><div>{html.escape(x)}</div></div>" for i, x in enumerate(inf.next_steps, 1))
    st.markdown(
        f"<div class='vd'>{pills}<div class='vtext'>{html.escape(inf.verdict)}</div>"
        f"<div class='vh'>Key drivers</div>{drivers}<div class='vh'>Recommended next steps</div>{steps}</div>",
        unsafe_allow_html=True,
    )
    with st.expander("Evidence behind this verdict", expanded=False):
        st.markdown(f"**What we see**  \n{inf.seen}")
        st.markdown(f"**What the sensors say**  \n{inf.sensors}")
        st.markdown("**What it suggests**")
        for item in inf.suggests:
            st.markdown(f"- {item}")


def render_meter(result: WaterQualityAssessment) -> None:
    st.subheader("Water quality meter")
    if result.water_quality_index is not None:
        st.plotly_chart(wqi_meter(result.water_quality_index, result.water_quality_status), width="stretch", config={"displayModeBar": False})
    else:
        st.markdown("<div class='kpi' style='--c:#778196'><div class='kn'>Water quality index</div><div class='kv'>Not Known</div><div class='ks'>Needs turbidity, pH and TDS sensor readings. The assessment below is based on the image only.</div></div>", unsafe_allow_html=True)


def render_observations(result: WaterQualityAssessment) -> None:
    st.subheader("Visual material cues")
    st.markdown("<div class='cue-gradient'></div><div class='cue-legend'><span>Lower attention</span><span>Higher attention</span></div>", unsafe_allow_html=True)
    st.caption("Colors organize image observations for review. They do not confirm chemicals or indicate a calibrated health risk.")
    if result.observations:
        for observation in result.observations:
            cue_color, cue_label = observation_color(observation.item)
            with st.container(border=True):
                source_label = "Visual observation" if observation.kind == "visual_observation" else "Sensor indication"
                source_color = "blue" if observation.kind == "visual_observation" else "gray"
                badge_cols = st.columns([1, 1])
                with badge_cols[0]:
                    st.badge(source_label, color=source_color, icon=":material/visibility:")
                with badge_cols[1]:
                    st.badge(cue_label, color=cue_color, icon=":material/flag:")
                st.markdown(f"**Observation**  \n{observation.item}")
                st.markdown(f"**Evidence**  \n{observation.evidence}")
    else:
        st.badge("No distinct visual cues reported", color="green", icon=":material/check_circle:")
        st.caption("An image with no obvious cue does not establish that water is safe.")


NK = "Not Known"


def nk(value) -> str:
    return NK if value is None or (isinstance(value, str) and not value.strip()) else str(value)


def score_kpi(label: str, score: int | None, color: str = "#138e9e", sub: str = "") -> str:
    return (f"<div class='kpi' style='--c:{color if score is not None else '#778196'}'><div class='kn'>{html.escape(label)}</div>"
            f"<div class='kv'>{NK if score is None else f'{score}/100'}</div><div class='ks'>{html.escape(sub)}</div></div>")


st.markdown("""
<style>
.stbl { width:100%; border-collapse:separate; border-spacing:0; background:#fff; border:1px solid #e6edf1; border-radius:14px; overflow:hidden; box-shadow:0 4px 14px #0c34440a; }
.stbl th { background:#eaf4f6; color:#15323d; text-align:left; font-size:.8rem; padding:9px 14px; }
.stbl td { padding:10px 14px; border-top:1px solid #eef3f5; color:#15323d; font-size:.92rem; vertical-align:top; }
.stbl td:nth-child(2) { white-space:nowrap; font-weight:700; } .stbl small { color:#627985; font-weight:600; }
</style>
""", unsafe_allow_html=True)


st.markdown("""
<style>
.chk { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:10px; }
.chk .r { background:#fff; border:1px solid #e6edf1; border-left:5px solid var(--c); border-radius:14px; padding:10px 14px; box-shadow:0 4px 14px #0c34440a; }
.chk .t { font-weight:700; font-size:.92rem; color:#15323d; } .chk .e { font-size:.8rem; color:#627985; margin-top:2px; }
.chk .pill { display:inline-block; background:var(--c); color:#fff; border-radius:99px; padding:1px 10px; font-size:.72rem; font-weight:800; margin-top:4px; }
</style>
""", unsafe_allow_html=True)


CHECK_STATE = {True: ("Present", "#D64550"), False: ("Not present", "#12A878"), None: ("Not Known", "#778196")}


def checklist_html(checks) -> str:
    rows = ""
    for c in checks:
        label, color = CHECK_STATE[c.present]
        rows += (f"<div class='r' style='--c:{color}'><div class='t'>{html.escape(c.item)}</div><span class='pill'>{label}</span>"
                 f"<div class='e'>{html.escape(nk(c.evidence)) if c.present is not None else ''}</div></div>")
    return f"<div class='chk'>{rows}</div>"


def render_checklist(rep) -> None:
    checks = getattr(rep, "contamination_checks", None)
    if not checks:
        return
    st.subheader("Contamination checklist")
    st.caption("Based on the image(s) and sensor values. Red = present · Green = not present · Grey = Not Known. Indicators only, not confirmed contaminants.")
    st.markdown(checklist_html(checks), unsafe_allow_html=True)


def first_sentence(text: str | None) -> str:
    if not text or not text.strip():
        return NK
    head = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
    return head


def render_agent_assessment(result: WaterQualityAssessment, images: list[tuple[str, bytes]] | None = None) -> None:
    rep, sc = result.agent, result.agent.scores
    rating_col = RATING_COL.get(sc.rating, "#778196")
    meter_col, verdict_col = st.columns([1, 1.4], gap="large", vertical_alignment="center")
    with meter_col:
        if sc.final_score is not None:
            st.plotly_chart(wqi_meter(sc.final_score, sc.rating or ""), width="stretch", config={"displayModeBar": False})
        else:
            st.markdown(score_kpi("Final score", None, sub="Not calculated; see the image check below."), unsafe_allow_html=True)
    with verdict_col:
        st.markdown(f"<div class='vd'><span class='vpill' style='--c:{rating_col}'>{html.escape(nk(sc.rating)).upper()}</span><div class='vtext'>{html.escape(nk(rep.overall_inference))}</div></div>", unsafe_allow_html=True)

    st.subheader("Image inference")
    val = rep.image_validation
    applicable = getattr(rep, "image_applicable", True)
    if not applicable:
        st.info("**Not Applicable.** No image was provided; this assessment is based on the sensor readings only.")
    else:
        (st.success if val.shows_water else st.error)(f"**{'Images show water' if val.shows_water else 'Images not suitable for assessment'}.** {nk(val.details)}")
    for i, o in enumerate(rep.image_observations or []):
        thumb_col, text_col = st.columns([1, 4], gap="medium")
        if images and i < len(images):
            thumb_col.image(images[i][1], width=190)
        with text_col:
            st.markdown(f"**{html.escape(nk(o.image))}**")
            for x in (o.visible_details or [NK])[:2]:
                st.markdown(f"- {x}")
            st.markdown(f"*May indicate:* {nk(first_sentence(' '.join(o.possible_interpretation[:1])))}")
    if not rep.image_observations:
        if images:
            st.image(images[0][1], width=190)
        st.markdown("Not Applicable" if not applicable else NK)

    st.subheader("Sensor inference")
    s = result.sensor_summary
    has_sensors = bool(s) and any(v is not None for v in (s.turbidity_ntu, s.ph, s.tds_mg_l))
    st.markdown(nk(getattr(rep, "sensor_inference", None)) if has_sensors else NK)
    by_name = {a.sensor: a for a in rep.sensor_assessments}
    rows = ""
    for key, label, value, unit in (("turbidity", "Turbidity", s.turbidity_ntu if s else None, "NTU"), ("pH", "pH", s.ph if s else None, ""), ("TDS", "TDS", s.tds_mg_l if s else None, "mg/L")):
        a = by_name.get(key)
        reading = f"{value:g} <small>{unit}</small>" if value is not None else NK
        line = NK if value is None or a is None else html.escape(first_sentence(a.reading_interpretation))
        rows += f"<tr><td><b>{label}</b></td><td>{reading}</td><td>{line}</td></tr>"
    st.markdown(f"<table class='stbl'><thead><tr><th>Sensor</th><th>Reading</th><th>Inference</th></tr></thead><tbody>{rows}</tbody></table>", unsafe_allow_html=True)

    render_checklist(rep)

    st.divider()
    st.header("Detailed assessment")
    st.subheader("Image observations")
    for o in rep.image_observations or []:
        with st.container(border=True):
            st.markdown(f"**{html.escape(nk(o.image))}**")
            left, right = st.columns(2)
            with left:
                st.markdown("**What is visible**")
                for x in o.visible_details or [NK]:
                    st.markdown(f"- {x}")
            with right:
                st.markdown("**What it may indicate**")
                for x in o.possible_interpretation or [NK]:
                    st.markdown(f"- {x}")
            if o.uncertainties:
                st.caption("Uncertainties: " + "; ".join(o.uncertainties))
    if not rep.image_observations:
        st.markdown("Not Applicable" if not applicable else NK)
    st.subheader("Sensor assessments")
    for key, label in (("turbidity", "Turbidity"), ("pH", "pH"), ("TDS", "TDS")):
        a = by_name.get(key)
        with st.container(border=True):
            st.markdown(f"**{label}** · {NK if a is None else nk(a.value)}")
            if a is None:
                st.markdown(f"{NK} (reading not provided)")
                continue
            st.markdown(f"- **What it measures:** {nk(a.what_it_measures)}\n- **This reading:** {nk(a.reading_interpretation)}\n- **Effect on assessment:** {nk(a.assessment_effect)}")
            if a.limitations:
                st.caption("Limitations: " + "; ".join(a.limitations))
    with st.expander("Score reasoning", expanded=False):
        st.markdown(f"**Image score** ({nk(sc.image_score)})  \n{nk(sc.image_score_reasoning)}")
        st.markdown(f"**Sensor score** ({nk(sc.sensor_score)})  \n{nk(sc.sensor_score_reasoning)}")
    with st.expander("Limitations", expanded=False):
        for limitation in result.limitations:
            st.markdown(f"- {limitation}")
    st.warning("Awareness assessment only. It describes apparent condition and is not a drinking-water, recreational-safety or regulatory determination.", icon="⚠️")
    st.caption(f"Sample {result.sample_id} · assessed {result.assessed_at.astimezone().strftime('%d %b %Y, %H:%M %Z')} · awareness agent · {nk(sc.calculation)}")
    json_col, pdf_col = st.columns(2)
    json_col.download_button("Download assessment JSON", result.model_dump_json(indent=2), file_name=f"{result.sample_id}-assessment.json", mime="application/json",
                             key=f"download-{result.sample_id}", width="stretch")
    pdf_col.download_button("Download dashboard report (PDF)", assessment_pdf_bytes(result.model_dump_json(), tuple(images or ())), file_name=f"{result.sample_id}-assessment.pdf",
                            mime="application/pdf", key=f"download-pdf-{result.sample_id}", width="stretch", icon=":material/picture_as_pdf:")


@st.cache_data(show_spinner=False)
def assessment_pdf_bytes(result_json: str, images: tuple) -> bytes:
    return assessment_pdf(WaterQualityAssessment.model_validate_json(result_json), list(images))


@st.cache_data(show_spinner=False)
def trends_pdf_bytes(df: pd.DataFrame, summary: pd.DataFrame, bodies: tuple, years: tuple, window: str) -> bytes:
    return trends_pdf(df, summary, list(bodies), years, window)


def render_assessment(result: WaterQualityAssessment, show_sensor_summary: bool = False, images: list[tuple[str, bytes]] | None = None) -> None:
    if result.agent is not None:
        return render_agent_assessment(result, images)
    status = result.water_quality_status
    st.caption(f"Sample {result.sample_id} · assessed {result.assessed_at.astimezone().strftime('%d %b %Y, %H:%M %Z')} · rubric {result.rubric_version}")
    st.warning("Screening estimate only. This is not a drinking-water safety or regulatory determination.", icon="⚠️")
    if show_sensor_summary and result.sensor_summary:
        with st.container(key="sensor-readings-output"):
            st.subheader("Sensor readings")
            sensor_cols = st.columns(3)
            sensor_cols[0].metric("Turbidity", "Not Known" if result.sensor_summary.turbidity_ntu is None else f"{result.sensor_summary.turbidity_ntu:g} NTU")
            sensor_cols[1].metric("pH", "Not Known" if result.sensor_summary.ph is None else f"{result.sensor_summary.ph:g}")
            sensor_cols[2].metric("TDS", "Not Known" if result.sensor_summary.tds_mg_l is None else f"{result.sensor_summary.tds_mg_l:g} mg/L")
    if result.inference is None:
        meter_col, cues_col = st.columns([1, 1], gap="large")
        with meter_col:
            render_meter(result)
        with cues_col:
            with st.container(border=True):
                render_observations(result)
    else:
        meter_col, story_col = st.columns([1, 1.4], gap="large")
        with meter_col:
            render_meter(result)
            if result.risk_level:
                risk_color = {"Low": "green", "Moderate": "orange", "High": "red"}[result.risk_level]
                st.badge(f"Contamination risk · {result.risk_level}", color=risk_color, icon=":material/warning:")
                st.caption("Based on image indicators plus sensor cross-checks. Indicators only, not confirmed.")
        with story_col:
            render_inference(result)
        st.subheader("Contamination indicators")
        st.caption("Colour = severity · ring = likelihood that the contamination is present · chips = supporting evidence. Cues are indicators, not confirmed chemistry.")
        st.markdown(finding_tiles(result.findings), unsafe_allow_html=True)
        if result.observations:
            with st.expander("Detailed image observations", expanded=False):
                render_observations(result)
    st.subheader("What informed this result")
    for item in result.reasoning:
        st.markdown(f"- {item}")
    with st.expander("Limitations", expanded=False):
        for limitation in result.limitations:
            st.markdown(f"- {limitation}")
    st.download_button(
        "Download assessment JSON", result.model_dump_json(indent=2),
        file_name=f"{result.sample_id}-assessment.json", mime="application/json",
        key=f"download-{result.sample_id}", width="stretch",
    )


CUES = {
    "garbage": ("Garbage", "W", "#D64550"),
    "algae": ("Green water", "A", "#2fae7a"),
    "mud": ("Muddy", "M", "#b5733a"),
    "foam": ("Foam / soap", "S", "#2aa6c4"),
    "oil": ("Oil sheen", "O", "#8a5cc7"),
    "disc": ("Discoloured", "D", "#E87924"),
    "clear": ("Clear water", "✓", "#12A878"),
}
SENSOR_SPECS = {
    "t": ("Turbidity", "NTU", 100, [(0, 5, "#12A878"), (5, 50, "#E5A50A"), (50, 100, "#D64550")], lambda v: 100 if v <= 1 else 90 if v <= 5 else 75 if v <= 10 else 45 if v <= 50 else 10),
    "ph": ("pH", "", 14, [(0, 5, "#D64550"), (5, 6.5, "#E5A50A"), (6.5, 8.5, "#12A878"), (8.5, 10, "#E5A50A"), (10, 14, "#D64550")], lambda v: 100 if 6.5 <= v <= 8.5 else 80 if 6 <= v <= 9 else 50 if 5 <= v <= 10 else 10),
    "tds": ("TDS", "mg/L", 2500, [(0, 300, "#12A878"), (300, 1000, "#E5A50A"), (1000, 2500, "#D64550")], lambda v: 100 if v <= 300 else 80 if v <= 600 else 55 if v <= 1000 else 30 if v <= 2000 else 10),
}
LAKE_DIR = Path(__file__).resolve().parent.parent / "examples" / "images" / "lakes"
SEED_ENTRIES = [
    ("Thirumanahalli Lake", "Bengaluru", dtime(8, 10), 35, 9.2, 850, ["algae", "garbage"], "thirumanahalli_lake.jpg"),
    ("Belandur Lake", "Bengaluru", dtime(8, 55), 48, 7.6, 1900, ["foam", "oil"], "belandur_lake.jpg"),
    ("Jakkur Lake", "Bengaluru", dtime(9, 30), 2.5, 7.3, 260, ["clear"], "jakkur_lake.jpg"),
    ("Hebbal Lake", "Bengaluru", dtime(10, 5), 62, 7.0, 480, ["mud"], "hebbal_lake.jpg"),
]

st.markdown("""
<style>
.ms { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }
.m { background:#fff; border:1px solid #e6edf1; border-radius:10px; padding:5px 8px; border-left:4px solid var(--c); }
.m .n { font-size:.62rem; color:#627985; font-weight:700; text-transform:uppercase; letter-spacing:.04em; }
.m .v { font-weight:800; font-size:.95rem; color:#15323d; } .m .v small { font-size:.6rem; color:#627985; font-weight:600; }
.mband { display:flex; height:5px; border-radius:9px; overflow:hidden; margin-top:3px; } .mband i { display:block; height:100%; }
.mpin { position:relative; height:8px; } .mpin b { position:absolute; transform:translateX(-50%); border:4px solid transparent; border-bottom:6px solid #123848; top:0; }
.ename { font-weight:800; font-size:1.02rem; color:#15323d; } .esub { color:#627985; font-size:.8rem; }
[class*="st-key-row-"] { background:#fff; border-radius:16px !important; box-shadow:0 4px 14px #0c34440a; transition:box-shadow .15s,border-color .15s; }
[class*="st-key-row-"]:hover { border-color:#16a6a1 !important; box-shadow:0 8px 22px #0b667026; }
[class*="st-key-blue-"] button { background:#1f6feb; border:1px solid #1f6feb; color:#fff; border-radius:10px; font-weight:700; }
[class*="st-key-blue-"] button:hover { background:#1a5fcc; border-color:#1a5fcc; color:#fff; }
[class*="st-key-blue-"] button:active, [class*="st-key-blue-"] button:focus { background:#1550ad; border-color:#1550ad; color:#fff; box-shadow:none; }
[class*="st-key-blue-"] button p { color:#fff; }
[class*="st-key-zoom-"] button { height:72px; min-height:72px; width:100%; border-radius:12px; border:2px solid #fff; box-shadow:0 4px 12px #0c344422; background-size:cover !important; background-position:center !important; color:transparent !important; position:relative; transition:transform .15s; }
[class*="st-key-zoom-"] button:hover { transform:scale(1.04); border-color:#16a6a1; }
[class*="st-key-zoom-"] button p { color:transparent !important; }
[class*="st-key-zoom-"] button:after { content:"🔍"; position:absolute; right:6px; bottom:4px; font-size:.7rem; background:#000a; border-radius:99px; padding:0 6px; color:#fff; }
</style>
""", unsafe_allow_html=True)


def sensor_mini(key: str, value: float) -> str:
    name, unit, mx, zones, scorer = SENSOR_SPECS[key]
    if value is None:
        return f"<div class='m' style='--c:#9aa9b2'><div class='n'>{name}</div><div class='v'>- <small>{unit}</small></div><div class='mband'><i style='width:100%;background:#e3e9ed'></i></div><div class='mpin'></div></div>"
    score = scorer(value)
    color = "#12A878" if score >= 80 else "#E5A50A" if score >= 50 else "#D64550"
    bands = "".join(f"<i style='width:{(b - a) / mx * 100:.2f}%;background:{c}'></i>" for a, b, c in zones)
    return (f"<div class='m' style='--c:{color}'><div class='n'>{name}</div><div class='v'>{value:g} <small>{unit}</small></div>"
            f"<div class='mband'>{bands}</div><div class='mpin'><b style='left:{min(100, value / mx * 100):.1f}%'></b></div></div>")


def sensor_widget(e: dict) -> str:
    return "<div class='ms'>" + sensor_mini("t", e["t"]) + sensor_mini("ph", e["ph"]) + sensor_mini("tds", e["tds"]) + "</div>"


@st.cache_data(show_spinner=False)
def thumb_b64(content: bytes) -> str:
    with Image.open(io.BytesIO(content)) as image:
        image = image.convert("RGB")
        image.thumbnail((260, 190))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=80)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def seed_payloads() -> list[dict]:
    day = datetime.now().date() - timedelta(days=1)
    return [{"body": body, "location": loc, "captured_at": datetime.combine(day, t), "turbidity": turb, "ph": ph, "tds": tds, "cues": cues,
             "image": (LAKE_DIR / fname).read_bytes(), "image_name": fname}
            for body, loc, t, turb, ph, tds, cues, fname in SEED_ENTRIES if (LAKE_DIR / fname).exists()]


def get_entries() -> list[dict]:
    seed_entries_if_empty(seed_payloads())
    entries = []
    for r in load_entries():
        dt = datetime.fromisoformat(r["captured_at"])
        dt = dt.astimezone().replace(tzinfo=None) if dt.tzinfo else dt
        entries.append({"id": r["id"], "body": r["body"], "loc": r["location"] or "—", "time": dt.time(), "dt": dt, "t": r["turbidity"], "ph": r["ph"],
                        "tds": r["tds"], "cues": r["cues"], "img_name": r["image_name"], "img": r["image"]})
    return sorted(entries, key=lambda x: x["dt"], reverse=True)


def when_label(e: dict) -> str:
    d = e["dt"].date() - datetime.now().date()
    return f"{e['time']:%H:%M} " + ("today" if d.days == 0 else "yesterday" if d.days == -1 else f"{e['dt']:%d %b %Y}")


def entry_sample_id(e: dict) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", e["body"].lower()).strip("-")
    return f"{slug}-{e['dt']:%Y%m%d}-{e['time']:%H%M}"


def get_api_key() -> str | None:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets.get("OPENAI_API_KEY")
        except Exception:
            api_key = None
    return api_key


@st.dialog("Photo", width="large")
def show_photo(e: dict) -> None:
    st.markdown(f"**{html.escape(e['body'])}** · {when_label(e)}", unsafe_allow_html=True)
    st.image(e["img"], width="stretch")


@st.dialog("New water-body entry", width="large")
def add_entry_dialog() -> None:
    st.caption(datetime.now().strftime("%A, %d %b %Y"))
    body = st.text_input("Water body", placeholder="e.g. Ulsoor Lake")
    loc_col, time_col = st.columns(2)
    loc = loc_col.text_input("Location", placeholder="Area / city")
    t = time_col.time_input("Reading time (today)", value=datetime.now().replace(second=0, microsecond=0).time())
    st.markdown("**Sensor readings**")
    c1, c2, c3 = st.columns(3)
    turb = c1.number_input("Turbidity (NTU)", min_value=0.0, max_value=100_000.0, value=None, step=0.1, placeholder="60")
    ph = c2.number_input("pH", min_value=0.0, max_value=14.0, value=None, step=0.1, placeholder="7.2")
    tds = c3.number_input("TDS (mg/L)", min_value=0.0, max_value=1_000_000.0, value=None, step=1.0, placeholder="450")
    if None not in (turb, ph, tds):
        st.markdown(sensor_widget({"t": turb, "ph": ph, "tds": tds}), unsafe_allow_html=True)
    cues = st.pills("Visual cues you see", list(CUES), selection_mode="multi", format_func=lambda k: f"{CUES[k][1]} {CUES[k][0]}") or []
    photo = st.file_uploader("Photo (JPG/JPEG/PNG)", type=["jpg", "jpeg", "png"])
    if photo:
        st.image(photo, width=220)
    if st.button("Add entry", type="primary", width="stretch"):
        try:
            if not body.strip():
                raise ValueError("Enter the water body name.")
            if None in (turb, ph, tds):
                raise ValueError("Enter all three sensor readings.")
            if "clear" in cues and len(cues) > 1:
                raise ValueError("'Clear water' cannot be combined with other cues.")
            if photo is not None:
                validate_images([(photo.name, photo.getvalue())])
        except ValueError as exc:
            st.error(str(exc))
            return
        save_entry(body.strip(), loc.strip() or None, datetime.combine(datetime.now().date(), t), turb, ph, tds, photo.getvalue() if photo else None, photo.name if photo else None, cues=list(cues), source="manual")
        st.rerun()


@st.dialog("Delete entry")
def delete_entry_dialog(e: dict) -> None:
    st.markdown(f"Delete **{html.escape(e['body'])}** ({when_label(e)})? This removes the entry and its image and cannot be undone.", unsafe_allow_html=True)
    yes, no = st.columns(2)
    if yes.button("Delete", key=f"confirm-delete-{e['id']}", type="primary", width="stretch"):
        delete_entry(e["id"])
        st.session_state.get("entry_results", {}).pop(e["id"], None)
        st.rerun()
    if no.button("Cancel", key=f"cancel-delete-{e['id']}", width="stretch"):
        st.rerun()


def entry_row(e: dict) -> None:
    if e["img"]:
        st.markdown(f"<style>.st-key-zoom-{e['id']} button {{ background:url(data:image/jpeg;base64,{thumb_b64(e['img'])}); }}</style>", unsafe_allow_html=True)
    with st.container(border=True, key=f"row-{e['id']}"):
        name_col, img_col, sens_col, open_col, del_col = st.columns([1.3, 0.9, 3.6, 1.2, 0.4], vertical_alignment="center", gap="medium")
        name_col.markdown(f"<div class='ename'>{html.escape(e['body'])}</div><div class='esub'>{html.escape(e['loc'])} · {when_label(e)}</div>", unsafe_allow_html=True)
        if not e["img"]:
            img_col.markdown("<div class='muted' style='text-align:center'>No image</div>", unsafe_allow_html=True)
        elif img_col.button("View photo", key=f"zoom-{e['id']}", help="Click to enlarge"):
            show_photo(e)
        sens_col.markdown(sensor_widget(e), unsafe_allow_html=True)
        if open_col.button("Open assessment →", key=f"open-{e['id']}", width="stretch", help="Assessed from the available data only" if None in (e["t"], e["ph"], e["tds"], e["img"]) else None):
            st.session_state["open_entry"] = e["id"]
            st.rerun(scope="app")
        if st.session_state.get("edit_mode") and del_col.button("", icon=":material/delete:", key=f"delete-{e['id']}", help="Delete this entry", type="tertiary"):
            delete_entry_dialog(e)


def run_entry_assessment(e: dict) -> WaterQualityAssessment:
    results = st.session_state.setdefault("entry_results", {})
    if e["id"] in results:
        return WaterQualityAssessment.model_validate(results[e["id"]])
    captured = e["dt"]
    sensor_data = SensorInput(sample_id=entry_sample_id(e), captured_at=captured, location=e["body"], sensors=Sensors(turbidity_ntu=e["t"], ph=e["ph"], tds_mg_l=e["tds"]))
    images = [(e["img_name"], e["img"])] if e["img"] else []
    if images:
        validate_images(images)
    with st.status("Assessing your sample…", expanded=True) as status:
        st.write("Validated sensor readings and image")
        st.write("Running the water-quality awareness agent on the image and readings")
        result = assess_with_agent(sensor_data, images, api_key=get_api_key(), reported_cues=[CUES[k][0] for k in e["cues"]])
        if result.water_quality_index is not None:
            save_assessment(result, captured.isoformat(), e["body"], entry_id=e["id"])
        status.update(label="Assessment complete", state="complete", expanded=False)
    results[e["id"]] = result.model_dump(mode="json")
    return result


def assessment_page() -> None:
    st.markdown("<div class='hero'><h1>💧 AquaLens AI</h1><p>Water quality screening from field readings and water-body images.</p></div>", unsafe_allow_html=True)
    entries = get_entries()
    open_id = st.session_state.get("open_entry")
    entry = next((x for x in entries if x["id"] == open_id), None)
    if entry:
        if st.button("← Back to entries"):
            st.session_state.pop("open_entry")
            st.rerun()
        st.subheader(f"{entry['body']} · {when_label(entry)}")
        try:
            render_assessment(run_entry_assessment(entry), images=[(entry["img_name"], entry["img"])] if entry["img"] else [])
        except ValueError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Assessment could not be completed: {exc}")
        return
    entries_list()


@st.fragment(run_every="10s")
def entries_list() -> None:
    entries = get_entries()
    head_col, _, refresh_col, add_col, edit_col = st.columns([2.2, 1.4, 1, 1, 0.35], vertical_alignment="center")
    head_col.markdown(f"#### Total Entries · {len(entries)}", unsafe_allow_html=True)
    editing = st.session_state.get("edit_mode", False)
    edit_col.button("", icon=":material/check:" if editing else ":material/edit:", key="toggle-edit", help="Done editing" if editing else "Edit entries (show delete icons)", type="tertiary",
                    on_click=lambda: st.session_state.update(edit_mode=not st.session_state.get("edit_mode", False)))
    refresh_col.button("Reload Entries", icon=":material/refresh:", key="blue-refresh-entries", width="stretch")
    if add_col.button("＋ Add Entry", key="blue-add-entry", width="stretch"):
        add_entry_dialog()
    if not entries:
        st.info("No entries yet. Add a water body with its readings, cues and photo.")
    for e in entries:
        entry_row(e)


st.markdown("""
<style>
.kpi { background:white; border:1px solid #e6edf1; border-radius:16px; padding:12px 16px; border-top:5px solid var(--c); box-shadow:0 6px 18px #0c34440b; }
.kpi .kn { font-weight:800; color:#15323d; font-size:.95rem; } .kpi .kv { font-size:1.9rem; font-weight:800; color:var(--c); line-height:1.15; }
.kpi .kd { font-size:.82rem; font-weight:700; color:#D64550; } .kpi .ks { font-size:.74rem; color:#627985; }
.decline { background:linear-gradient(120deg,#fdecee,#fff); border:1px solid #f4c2c7; border-left:6px solid #D64550; border-radius:14px; padding:12px 16px; margin:.4rem 0 1rem; color:#15323d; }
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def demo_history() -> pd.DataFrame:
    return generate_demo_history()


LIVE_SYMBOL = {"Live · Image + sensor": "star", "Live · Image only": "diamond", "Live · Sensor only": "square"}


def style_fig(fig: go.Figure, height: int = 380) -> go.Figure:
    fig.update_layout(font={"color": "#15323d"}, height=height, plot_bgcolor="white", paper_bgcolor="rgba(0,0,0,0)", margin={"l": 10, "r": 10, "t": 30, "b": 10}, legend={"orientation": "h", "y": 1.12})
    fig.update_xaxes(gridcolor="#eef3f5")
    fig.update_yaxes(gridcolor="#eef3f5")
    return fig


def render_score_trend(df: pd.DataFrame, bodies: list, window: str) -> None:
    st.subheader("Score over the years")
    fig = go.Figure()
    for lo, hi, color in [(0, 20, "#f4c2c7"), (20, 40, "#f8d3bd"), (40, 60, "#fbe6a8"), (60, 80, "#c2eae4"), (80, 100, "#b9e7c2")]:
        fig.add_hrect(y0=lo, y1=hi, fillcolor=color, opacity=.28, line_width=0)
    for body in bodies:
        g = df[df["water_body"] == body]
        if g.empty:
            continue
        c = body_color(body)
        demo_g, live_g = g[g["source"] == "Demo history"], g[g["source"] != "Demo history"]
        fig.add_scatter(x=demo_g["time"], y=demo_g["wqi"], mode="markers", marker={"size": 4, "color": c, "opacity": .22}, name=f"{body} readings", legendgroup=body, showlegend=False,
                        hovertemplate="%{x|%d %b %Y}<br>WQI %{y}<extra>" + body + "</extra>")
        fig.add_scatter(x=g["time"], y=rolling_mean(g, "wqi", window), mode="lines", line={"color": c, "width": 3}, name=body, legendgroup=body)
        tl = trend_line(g)
        fig.add_scatter(x=tl["time"], y=tl["trend"], mode="lines", line={"color": c, "width": 1.5, "dash": "dash"}, name=f"{body} trend", legendgroup=body, showlegend=False, hoverinfo="skip")
        if not live_g.empty:
            fig.add_scatter(x=live_g["time"], y=live_g["wqi"], mode="markers", marker={"size": 13, "color": c, "symbol": live_g["source"].map(LIVE_SYMBOL).fillna("star").tolist(), "line": {"color": "white", "width": 1}},
                            name=f"{body} live", legendgroup=body, showlegend=False, text=live_g["source"], hovertemplate="%{x|%d %b %Y %H:%M}<br>Score %{y}<br>%{text}<extra>" + body + "</extra>")
    fig.update_yaxes(range=[0, 100], title="Score (0-100)")
    st.plotly_chart(style_fig(fig, 430), width="stretch")
    st.caption("Faint dots: weekly readings. Solid line: rolling average. Dashed line: linear trend. Markers: assessments from this app. Background bands: rating ranges (Terrible, Poor, Fair, Good, Very good).")


def history_page_classic() -> None:
    st.markdown("<div class='hero'><h1>📈 AquaLens Trends</h1><p>Multi-year trends of the score, sensor readings and visual indicators for each water body, including assessments run by the awareness agent.</p></div>", unsafe_allow_html=True)
    data = merge_live(demo_history(), load_history())
    data["status"] = data["wqi"].map(rating_for)
    all_bodies = list(BODIES) + sorted(b for b in data["water_body"].unique() if b not in BODIES)
    st.caption("Demonstration dataset: about 10 years of weekly readings generated for the demo water bodies (synthetic, not measured). Assessments run in this app are added as markers using the agent's final score (the 0-100 score and rating scale used on the Analyze page): star = image + sensor, diamond = image only, square = sensor only.")
    years = sorted(data["time"].dt.year.unique())
    f1, f2, f3 = st.columns([2, 2, 1.2])
    bodies = f1.multiselect("Water bodies", all_bodies, default=all_bodies)
    y0, y1 = f2.select_slider("Years", options=years, value=(years[0], years[-1]))
    window = {"3 months": "91D", "6 months": "182D", "12 months": "365D"}[f3.selectbox("Smoothing", ["3 months", "6 months", "12 months"], index=1)]
    df = data[data["water_body"].isin(bodies) & data["time"].dt.year.between(y0, y1)].sort_values(["water_body", "time"]).reset_index(drop=True)
    if df.empty:
        st.info("Select at least one water body and a year range with data.")
        return
    df["year"] = df["time"].dt.year
    summary = body_summary(df).set_index("water_body")

    cols = st.columns(len(summary))
    for col, (body, r) in zip(cols, summary.iterrows()):
        latest = int(round(r["latest_year_avg"]))
        col.markdown(
            f"<div class='kpi' style='--c:{body_color(body)}'><div class='kn'>{html.escape(body)}</div><div class='kv'>{latest}<small style='font-size:.9rem;color:#627985'> Score · {rating_for(latest)}</small></div>"
            f"<div class='kd' style='color:{'#D64550' if r['change'] < 0 else '#12A878'}'>{'▼' if r['change'] < 0 else '▲'} {abs(r['change']):.1f} pts since {y0}</div>"
            f"<div class='ks'>{r['slope_per_year']:+.2f} WQI pts/year · {int(r['readings'])} readings</div></div>", unsafe_allow_html=True)
    declining = summary[summary["slope_per_year"] < 0]
    if len(declining) == len(summary):
        st.markdown(f"<div class='decline'><b>Declining trend in every selected water body.</b> Average slope {summary['slope_per_year'].mean():+.2f} WQI points per year; steepest decline in <b>{html.escape(summary['slope_per_year'].idxmin())}</b> ({summary['slope_per_year'].min():+.2f}/yr).</div>", unsafe_allow_html=True)
    else:
        st.markdown(f"<div class='decline'><b>{len(declining)} of {len(summary)} selected water bodies show a declining trend.</b></div>", unsafe_allow_html=True)

    render_score_trend(df, bodies, window)

    left, right = st.columns(2)
    with left:
        st.subheader("Rate of change")
        bar = go.Figure(go.Bar(x=summary["slope_per_year"], y=summary.index, orientation="h", marker_color=[body_color(b) for b in summary.index],
                               text=[f"{v:+.2f}" for v in summary["slope_per_year"]], textposition="outside"))
        bar.update_xaxes(title="Score points per year (negative = declining)", zeroline=True, zerolinecolor="#15323d")
        st.plotly_chart(style_fig(bar, 320), width="stretch")
    with right:
        st.subheader("Yearly average score")
        pivot = df.pivot_table(index="water_body", columns="year", values="wqi", aggfunc="mean")
        heat = px.imshow(pivot.round(0), text_auto=".0f", aspect="auto", zmin=0, zmax=100, color_continuous_scale=["#D64550", "#E87924", "#E5A50A", "#1B9AAA", "#12A878"])
        heat.update_layout(coloraxis_showscale=False)
        st.plotly_chart(style_fig(heat, 320), width="stretch")

    st.subheader("Sensor trends")
    tabs = st.tabs(["Turbidity · NTU", "pH", "TDS · mg/L"])
    refs = {"turbidity_ntu": [(5, "#12A878", "Low"), (50, "#D64550", "High")], "ph": [(6.5, "#E5A50A", "6.5"), (8.5, "#E5A50A", "8.5")], "tds_mg_l": [(300, "#12A878", "300"), (1000, "#D64550", "1000")]}
    for tab, field, label in zip(tabs, ["turbidity_ntu", "ph", "tds_mg_l"], ["Turbidity (NTU)", "pH", "TDS (mg/L)"]):
        with tab:
            sf = go.Figure()
            for body in bodies:
                g = df[df["water_body"] == body]
                if not g.empty:
                    sf.add_scatter(x=g["time"], y=rolling_mean(g, field, window), mode="lines", line={"color": body_color(body), "width": 2.5}, name=body)
            for y, c, _ in refs[field]:
                sf.add_hline(y=y, line_dash="dot", line_color=c, opacity=.6)
            sf.update_yaxes(title=label)
            st.plotly_chart(style_fig(sf, 330), width="stretch")
    st.caption("Dotted lines show reference band edges for each sensor. Lines are rolling averages; readings that were not provided (Not Known) are skipped.")

    a, b = st.columns(2)
    focus = a.selectbox("Focus water body", bodies if bodies else list(BODIES))
    g = df[df["water_body"] == focus]
    with a:
        st.subheader(f"Status mix by year · {focus}")
        mix = g.groupby(["year", "status"]).size().reset_index(name="n")
        mix["share"] = mix["n"] / mix.groupby("year")["n"].transform("sum") * 100
        mixfig = px.bar(mix, x="year", y="share", color="status", color_discrete_map=RATING_COL, category_orders={"status": RATING_ORDER}, labels={"share": "% of readings", "year": "Year", "status": "Status"})
        st.plotly_chart(style_fig(mixfig, 340), width="stretch")
    with b:
        st.subheader(f"Visual indicators by year · {focus}")
        inc = g.groupby("year")[CUE_COLUMNS].mean().mul(100).reset_index().melt("year", var_name="cue", value_name="share").dropna(subset=["share"])
        inc["cue"] = inc["cue"].map(CUE_LABELS)
        if inc.empty:
            st.markdown("Not Known (no visual indicators recorded for this water body)")
        else:
            incfig = px.line(inc, x="year", y="share", color="cue", markers=True, labels={"share": "% of readings reporting cue", "year": "Year", "cue": "Indicator"})
            st.plotly_chart(style_fig(incfig, 340), width="stretch")
    st.caption("Indicators are visual cues recorded with each demo reading; assessments run in this app do not record them yet (Not Known). They are not confirmed contaminants.")

    history_tail(df, summary, bodies, y0, y1, window)


def history_tail(df: pd.DataFrame, summary: pd.DataFrame, bodies: list, y0: int, y1: int, window: str, show_stored: bool = True, show_table: bool = True) -> None:
    if show_table:
        st.subheader("Readings")
    table = df[["water_body", "time", "wqi", "status", "turbidity_ntu", "ph", "tds_mg_l", "source"]].sort_values("time", ascending=False).copy()
    table["time"] = table["time"].dt.strftime("%Y-%m-%d %H:%M")
    for c in ("turbidity_ntu", "ph", "tds_mg_l"):
        table[c] = table[c].map(lambda v: "Not Known" if pd.isna(v) else f"{v:g}")
    if show_table:
        st.dataframe(table, width="stretch", hide_index=True, height=300)
    csv_col, pdf_col = st.columns(2)
    csv_col.download_button("Download filtered readings (CSV)", table.to_csv(index=False), file_name="aqualens-trends.csv", mime="text/csv", width="stretch")
    pdf_col.download_button("Download trends report (PDF)", trends_pdf_bytes(df, summary.reset_index().set_index("water_body"), tuple(bodies), (y0, y1), window), file_name="aqualens-trends.pdf",
                            mime="application/pdf", width="stretch", icon=":material/picture_as_pdf:")

    stored = load_history()
    if show_stored and not stored.empty:
        with st.expander("Assessments run in this app"):
            stored["time"] = pd.to_datetime(stored["captured_at"].fillna(stored["assessed_at"]), utc=True, errors="coerce", format="ISO8601")
            stored = stored.dropna(subset=["time"]).sort_values("time", ascending=False)
            stored["rating"] = stored["wqi"].map(lambda v: rating_for(int(v)) if pd.notna(v) else None)
            shown = stored[["sample_id", "time", "wqi", "rating", "assessment_type", "image_score", "sensor_score", "turbidity_ntu", "ph", "tds_mg_l", "location"]].copy()
            shown["assessment_type"] = shown["assessment_type"].fillna("Image + sensor")
            shown = shown.rename(columns={"wqi": "final_score"})
            shown["time"] = shown["time"].dt.strftime("%Y-%m-%d %H:%M UTC")
            shown = shown.apply(lambda col: col.map(lambda v: "Not Known" if pd.isna(v) else f"{v:g}" if isinstance(v, float) else str(v)))
            st.dataframe(shown, width="stretch", hide_index=True)
            sample = st.selectbox("View full assessment", stored["sample_id"].tolist())
            result = load_assessment(sample)
            if result:
                entry_id = stored.loc[stored["sample_id"] == sample, "entry_id"].iloc[0]
                image = load_entry_image(int(entry_id)) if pd.notna(entry_id) else None
                render_assessment(result, show_sensor_summary=True, images=[image] if image else None)


HISTORY_CSS = """
<style>
.cmp { display:grid; grid-template-columns:repeat(auto-fill,minmax(210px,1fr)); gap:14px; margin:.4rem 0 1rem; }
.cmp .tile2 { background:#fff; border:1.5px solid #b4e8e6; border-top:5px solid var(--c); border-radius:20px; padding:14px 16px; box-shadow:0 10px 28px #0f9b9518; }
.cmp .top { display:flex; justify-content:space-between; align-items:center; gap:8px; } .cmp .nm { font-weight:700; font-size:.92rem; color:#0a2a54; }
.cmp .pl { background:var(--p); color:#fff; border-radius:99px; padding:2px 11px; font-size:.7rem; font-weight:700; white-space:nowrap; }
.cmp .mid { display:flex; align-items:flex-end; justify-content:space-between; gap:8px; } .cmp .sv { font-size:2rem; font-weight:800; color:var(--c); line-height:1.1; }
.cmp .dl { font-size:.76rem; font-weight:700; } .cmp .asof { font-size:.68rem; color:#627985; } .cmp .msr { display:flex; justify-content:space-between; font-size:.74rem; color:#365b68; margin-top:8px; } .cmp .msr b { display:block; color:#0a2a54; }
.heat2 { width:100%; table-layout:fixed; border-collapse:separate; border-spacing:4px; border:none !important; } .heat2 th, .heat2 td { border:none !important; background:transparent; }
.heat2 th { text-align:left; font-size:.72rem; font-weight:700; color:#0a2a54; padding:2px; } .heat2 th:first-child { width:24%; font-size:.8rem; }
.heat2 td { color:#fff; font-weight:800; text-align:center; border-radius:10px; padding:11px 2px; font-size:.78rem; } .heat2 td.nk { background:#e3e9ed; color:#627985; font-size:.55rem; font-weight:700; }
.feed { display:flex; gap:12px; background:#fff; border:1.5px solid #b4e8e6; border-radius:18px; padding:10px; margin-bottom:10px; box-shadow:0 6px 18px #0f9b9512; }
.feed .th { width:96px; height:72px; object-fit:cover; border-radius:14px; border:2px solid #fff; box-shadow:0 4px 12px #0c344422; flex:none; } .feed .noimg { width:96px; height:72px; border-radius:14px; background:#e4f6f7; color:#627985; display:grid; place-items:center; font-size:.7rem; flex:none; }
.feed .fb { flex:1; min-width:0; } .feed .fh { display:flex; gap:10px; align-items:center; } .feed .fh b { color:#0a2a54; } .feed .sc { margin-left:auto; font-weight:800; font-size:1.2rem; color:#0a2a54; } .feed .sc small { font-size:.7rem; color:#627985; }
.feed .pl { background:var(--p); color:#fff; border-radius:99px; padding:2px 10px; font-size:.68rem; font-weight:700; } .feed .bar { height:7px; border-radius:9px; background:#e3eef0; margin-top:6px; overflow:hidden; } .feed .bar i { display:block; height:100%; } .feed .bar.mix { display:flex; }
.feed .sens { display:flex; gap:14px; font-size:.76rem; color:#365b68; margin-top:5px; flex-wrap:wrap; }
.hbar { display:grid; grid-template-columns:150px 1fr 90px; gap:10px; align-items:center; font-size:.82rem; margin-bottom:10px; color:#0a2a54; }
.hbar .hb { height:12px; border-radius:9px; background:#e3eef0; position:relative; overflow:hidden; } .hbar .hb i { position:absolute; left:0; top:0; bottom:0; border-radius:9px; }
</style>
"""
SENSOR_FIELDS = {"Turbidity": ("turbidity_ntu", "NTU"), "pH": ("ph", ""), "TDS": ("tds_mg_l", "mg/L")}


def sparkline_svg(values: list[float], color: str, w: int = 120, h: int = 40) -> str:
    vals = [v for v in values if pd.notna(v)]
    if len(vals) < 2:
        return f"<svg width='{w}' height='{h}'><line x1='2' y1='{h / 2}' x2='{w - 2}' y2='{h / 2}' stroke='{color}' stroke-width='2'/></svg>"
    lo, hi = min(vals) - 2, max(vals) + 2
    pts = " ".join(f"{2 + i * (w - 4) / (len(vals) - 1):.1f},{h - 3 - (v - lo) / (hi - lo) * (h - 6):.1f}" for i, v in enumerate(vals))
    return f"<svg width='{w}' height='{h}'><polyline points='{pts}' fill='none' stroke='{color}' stroke-width='2.2' stroke-linejoin='round'/></svg>"


def latest_value(g: pd.DataFrame, field: str, unit: str) -> str:
    v = g.sort_values("time")[field].dropna()
    if v.empty:
        return NK
    return f"{round(v.iloc[-1], 0 if field == 'tds_mg_l' else 1):g}" + (f" {unit}" if unit else "")


def render_assessment_feed(bodies: list) -> None:
    stored = load_history()
    if stored.empty:
        return
    names = {b.lower(): b for b in BODIES}
    loc = stored["location"].fillna("").str.strip()
    stored["water_body"] = loc.str.lower().map(names).fillna(loc).replace("", "Unlabelled sample")
    stored = stored[stored["water_body"].isin(bodies)]
    stored["time"] = pd.to_datetime(stored["captured_at"].fillna(stored["assessed_at"]), utc=True, errors="coerce", format="ISO8601").dt.tz_convert(None)
    stored = stored.dropna(subset=["time", "wqi"]).sort_values("time", ascending=False)
    if stored.empty:
        return
    st.subheader("Assessments by water source")
    st.caption("All assessments run in this app, consolidated for each water source.")
    fmt = lambda v, u="": NK if pd.isna(v) else f"{v:g}{u}"
    order = stored.groupby("water_body")["time"].max().sort_values(ascending=False).index
    cards = []
    for body in order:
        g = stored[stored["water_body"] == body]
        avg = int(round(g["wqi"].mean()))
        rating = rating_for(avg)
        latest = g.iloc[0]
        image = next((load_entry_image(int(e)) for e in g["entry_id"].dropna()[:5] if load_entry_image(int(e))), None)
        thumb = f"<img class='th' src='data:image/jpeg;base64,{thumb_b64(image[1])}'>" if image else "<div class='noimg'>No image</div>"
        counts = g["wqi"].astype(int).map(rating_for).value_counts()
        mix = "".join(f"<i title='{r}: {counts[r]}' style='width:{counts[r] / len(g) * 100:.1f}%;background:{RATING_COL[r]}'></i>" for r in RATING_COL if r in counts)
        avg_of = lambda col, nd: round(g[col].mean(), nd) if g[col].notna().any() else float("nan")
        sens = f"<span>Avg turbidity <b>{fmt(avg_of('turbidity_ntu', 1), ' NTU')}</b></span><span>pH <b>{fmt(avg_of('ph', 1))}</b></span><span>TDS <b>{fmt(avg_of('tds_mg_l', 0), ' mg/L')}</b></span>"
        cards.append(f"<div class='feed'>{thumb}<div class='fb'><div class='fh'><b>{html.escape(body)}</b><span class='pl' style='--p:{RATING_COL[rating]}'>{rating}</span><span class='sc'>{avg}<small>/100 avg</small></span></div>"
                     f"<div class='muted'>{len(g)} assessment{'s' if len(g) != 1 else ''} · range {int(g['wqi'].min())}-{int(g['wqi'].max())} · latest {int(latest['wqi'])} on {latest['time']:%d %b %Y, %H:%M}</div>"
                     f"<div class='bar mix'>{mix}</div><div class='sens'>{sens}</div></div></div>")
    left, right = st.columns(2, gap="medium")
    left.markdown("".join(cards[0::2]), unsafe_allow_html=True)
    right.markdown("".join(cards[1::2]), unsafe_allow_html=True)
    with st.expander("Open a full assessment"):
        sample = st.selectbox("Assessment", stored["sample_id"].tolist(), format_func=lambda sid: f"{stored.loc[stored['sample_id'] == sid, 'water_body'].iloc[0]} · {stored.loc[stored['sample_id'] == sid, 'time'].iloc[0]:%d %b %Y %H:%M}")
        result = load_assessment(sample)
        if result:
            entry_id = stored.loc[stored["sample_id"] == sample, "entry_id"].iloc[0]
            image = load_entry_image(int(entry_id)) if pd.notna(entry_id) else None
            render_assessment(result, show_sensor_summary=True, images=[image] if image else None)


def render_score_overview(df: pd.DataFrame, bodies: list) -> None:
    st.subheader("Score over the years")
    fig = go.Figure()
    bands = [(0, 20, "Terrible", "#f4c2c7"), (20, 40, "Poor", "#f8d3bd"), (40, 60, "Fair", "#fbe6a8"), (60, 80, "Good", "#c9eef0"), (80, 100, "Very good", "#c3ecd0")]
    for lo, hi, label, color in bands:
        fig.add_hrect(y0=lo, y1=hi, fillcolor=color, opacity=.38, line_width=0, layer="below")
        fig.add_annotation(xref="paper", x=.004, y=(lo + hi) / 2, text=label.upper(), showarrow=False, xanchor="left", font={"size": 9, "color": "#4f7480"}, opacity=.8)
    ends = []
    for body in bodies:
        g = df[df["water_body"] == body].sort_values("time")
        if g.empty:
            continue
        color = body_color(body)
        long_history = len(g) >= 12 and (g["time"].max() - g["time"].min()).days > 90
        if long_history:
            y = rolling_mean(g, "wqi", "91D")
            fig.add_scatter(x=g["time"], y=y, mode="lines", line={"color": color, "width": 3.2, "shape": "spline", "smoothing": .7}, name=body, legendgroup=body,
                            hovertemplate="%{x|%d %b %Y}<br><b>%{y:.0f}</b><extra>" + body + "</extra>")
        elif len(g) > 1:
            fig.add_scatter(x=g["time"], y=g["wqi"], mode="lines", line={"color": color, "width": 2.4, "dash": "dot"}, name=body, legendgroup=body, hoverinfo="skip")
        live = g[g["source"] != "Demo history"]
        if not live.empty:
            fig.add_scatter(x=live["time"], y=live["wqi"], mode="markers", marker={"size": 9, "color": color, "symbol": live["source"].map(LIVE_SYMBOL).fillna("star").tolist(), "line": {"color": "white", "width": 1.5}},
                            name=body, legendgroup=body, showlegend=not long_history and len(g) <= 1,
                            hovertemplate="%{x|%d %b %Y %H:%M}<br><b>%{y}</b><br>%{text}<extra>" + body + "</extra>", text=live["source"])
        ends.append([body, color, g["time"].iloc[-1], float(g["wqi"].iloc[-1])])
    ends.sort(key=lambda e: e[3])
    shown = []
    for e in ends:
        shown.append(max(e[3], shown[-1] + 5.5) if shown else e[3])
    for (body, color, t, score), y in zip(ends, shown):
        fig.add_scatter(x=[t], y=[score], mode="markers", marker={"size": 11, "color": color, "line": {"color": "white", "width": 2.5}}, showlegend=False, hoverinfo="skip")
        fig.add_annotation(x=t, y=y, text=f"<b>{int(score)}</b> {body if len(body) < 20 else body[:18] + '…'}", showarrow=False, xanchor="left", xshift=12, font={"size": 11, "color": color})
    fig.update_yaxes(range=[0, 100], tickvals=[0, 20, 40, 60, 80, 100], title=None, showgrid=False, zeroline=False, tickfont={"size": 10})
    fig.update_xaxes(showgrid=False, tickfont={"size": 10}, range=[df["time"].min(), df["time"].max() + pd.Timedelta(days=30)], rangeselector={"buttons": [{"count": 1, "label": "1Y", "step": "year", "stepmode": "backward"}, {"count": 3, "label": "3Y", "step": "year", "stepmode": "backward"},
                                                                                       {"count": 5, "label": "5Y", "step": "year", "stepmode": "backward"}, {"step": "all", "label": "All"}],
                                                       "bgcolor": "#e4f6f7", "activecolor": "#17b3ad", "font": {"size": 11, "color": "#0a2a54"}, "x": 0, "y": 1.12})
    fig.update_layout(hovermode="closest", showlegend=False)
    fig = style_fig(fig, 440)
    fig.update_layout(margin={"l": 10, "r": 170, "t": 50, "b": 10}, plot_bgcolor="rgba(255,255,255,.55)")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption("Smoothed score for each water body. Labels show each one's latest score. Star, diamond and square markers are assessments run in this app (image + sensor, image only, sensor only). Demo history is synthetic.")


def history_page() -> None:
    if os.getenv("AQUALENS_HISTORY_LAYOUT", "compare").lower() == "classic":
        return history_page_classic()
    st.markdown("<div class='hero'><h1>📈 AquaLens Trends</h1><p>Compare every water body at a glance: score, rating, trend and latest readings.</p></div>", unsafe_allow_html=True)
    st.markdown(HISTORY_CSS, unsafe_allow_html=True)
    data = merge_live(demo_history(), load_history())
    data["status"] = data["wqi"].map(rating_for)
    all_bodies = list(BODIES) + sorted(b for b in data["water_body"].unique() if b not in BODIES)
    years = sorted(data["time"].dt.year.unique())
    bodies = all_bodies
    y0, y1 = st.columns([1.4, 2.2])[0].select_slider("Years", options=years, value=(years[0], years[-1]))
    df = data[data["water_body"].isin(bodies) & data["time"].dt.year.between(y0, y1)].sort_values(["water_body", "time"]).reset_index(drop=True)
    if df.empty:
        st.info("Select at least one water body and a year range with data.")
        return
    df["year"] = df["time"].dt.year
    window = "182D"
    summary = body_summary(df).set_index("water_body")

    tiles = ""
    for body in summary.index:
        g = df[df["water_body"] == body].sort_values("time")
        latest = int(g["wqi"].iloc[-1])
        rating = rating_for(latest)
        prev = int(g["wqi"].iloc[-2]) if len(g) > 1 else None
        diff = "First reading" if prev is None else f"{'▲' if latest >= prev else '▼'} {abs(latest - prev)} pts vs previous"
        diff_color = "#627985" if prev is None else "#159447" if latest >= prev else "#c93649"
        spark = sparkline_svg(rolling_mean(g, "wqi", "91D").tolist(), body_color(body))
        sensors = "".join(f"<span>{label}<b>{latest_value(g, field, unit)}</b></span>" for label, (field, unit) in SENSOR_FIELDS.items())
        tiles += (f"<div class='tile2' style='--c:{body_color(body)}'><div class='top'><span class='nm'>{html.escape(body)}</span><span class='pl' style='--p:{RATING_COL[rating]}'>{rating}</span></div>"
                  f"<div class='mid'><div><div class='sv'>{latest}</div><div class='dl' style='color:{diff_color}'>{diff}</div><div class='asof'>as of {g['time'].iloc[-1]:%d %b %Y}</div></div>{spark}</div>"
                  f"<div class='msr'>{sensors}</div></div>")
    st.markdown(f"<div class='cmp'>{tiles}</div>", unsafe_allow_html=True)

    render_score_overview(df, list(summary.index))

    left, right = st.columns([1.3, 1], gap="large")
    with left:
        st.subheader("Yearly average score")
        pivot = df.pivot_table(index="water_body", columns="year", values="wqi", aggfunc="mean").reindex(list(summary.index))
        head = "<tr><th></th>" + "".join(f"<th>{y}</th>" for y in pivot.columns) + "</tr>"
        rows = ""
        for body, row in pivot.iterrows():
            cells = "".join("<td class='nk'>Not Known</td>" if pd.isna(v) else f"<td style='background:{RATING_COL[rating_for(int(round(v)))]}'>{int(round(v))}</td>" for v in row)
            rows += f"<tr><th>{html.escape(body)}</th>{cells}</tr>"
        st.markdown(f"<table class='heat2'>{head}{rows}</table>", unsafe_allow_html=True)
        st.caption("Colours follow the rating scale (Terrible, Poor, Fair, Good, Very good). Not Known = no data for that year.")
    with right:
        sensor = st.radio("Latest reading", list(SENSOR_FIELDS), horizontal=True, label_visibility="collapsed")
        field, unit = SENSOR_FIELDS[sensor]
        st.subheader(f"{sensor} now" + (f" ({unit})" if unit else ""))
        latest = {b: df[df["water_body"] == b].sort_values("time")[field].dropna() for b in summary.index}
        known = {b: float(v.iloc[-1]) for b, v in latest.items() if not v.empty}
        top = max(known.values(), default=1) or 1
        bars = ""
        for body in summary.index:
            if body in known:
                bars += f"<div class='hbar'><span>{html.escape(body)}</span><div class='hb'><i style='width:{max(known[body] / top * 100, 2):.0f}%;background:{body_color(body)}'></i></div><b>{known[body]:g} {unit}</b></div>"
            else:
                bars += f"<div class='hbar'><span>{html.escape(body)}</span><div class='hb'></div><b>{NK}</b></div>"
        st.markdown(bars, unsafe_allow_html=True)
        st.caption({"Turbidity": "Shorter bar = clearer water.", "pH": "Around 7 is neutral.", "TDS": "Shorter bar = fewer dissolved solids."}[sensor])

    render_assessment_feed(bodies)
    history_tail(df, summary, bodies, y0, y1, window, show_stored=False, show_table=False)


apply_theme()

st.sidebar.markdown("# 💧 AquaLens AI")
st.sidebar.caption("Water quality screening")
page = st.sidebar.radio("Navigate", ["Analyze sample", "History & trends"], label_visibility="collapsed")
if page == "Analyze sample":
    assessment_page()
else:
    history_page()

st.caption(
    "Disclaimer: This app provides a provisional screening estimate, not a drinking-water safety test. "
    "Visual observations cannot confirm chemicals, pathogens, or concentrations. Use certified laboratory "
    "testing and applicable local standards to determine water suitability."
)
