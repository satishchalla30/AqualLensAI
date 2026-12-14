"""PDF reports for an assessment and for the History & trends page."""
from __future__ import annotations

import io
import re
from datetime import datetime
from xml.sax.saxutils import escape

import matplotlib
import matplotlib.dates as mdates

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_CENTER  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.platypus import Image as RLImage  # noqa: E402
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

from .schemas import WaterQualityAssessment, rating_for  # noqa: E402
from .trends import body_color, rolling_mean, trend_line  # noqa: E402

NK = "Not Known"
TEAL, INK, MUTED = colors.HexColor("#0b6670"), colors.HexColor("#15323d"), colors.HexColor("#627985")
RATING_HEX = {"Very good": "#159447", "Good": "#138e9e", "Fair": "#d89a00", "Poor": "#e36b2c", "Terrible": "#c93649"}
CHECK_HEX = {True: ("Present", "#D64550"), False: ("Not present", "#12A878"), None: (NK, "#778196")}
DISCLAIMER = "Awareness assessment only. It describes apparent condition and is not a drinking-water, recreational-safety or regulatory determination."

_base = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_base["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=10, textColor=MUTED)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=16, spaceBefore=10, spaceAfter=4, textColor=TEAL)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=6, spaceAfter=2)
BIG = ParagraphStyle("big", parent=BODY, fontName="Helvetica-Bold", fontSize=30, leading=34, alignment=TA_CENTER)
CELL_C = ParagraphStyle("cellc", parent=BODY, alignment=TA_CENTER, fontName="Helvetica-Bold", textColor=colors.white, fontSize=8)


def clean(text) -> str:
    if text is None or (isinstance(text, str) and not text.strip()):
        return NK
    return str(text).encode("cp1252", "replace").decode("cp1252")


def P(text, style=BODY) -> Paragraph:
    return Paragraph(escape(clean(text)), style)


def first_sentence(text) -> str:
    if not text or not str(text).strip():
        return NK
    return re.split(r"(?<=[.!?])\s", str(text).strip(), maxsplit=1)[0]


def bullets(items) -> list:
    return [P("- " + x) for x in (items or [NK])]


def _doc(buf: io.BytesIO, title: str) -> SimpleDocTemplate:
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(15 * mm, 9 * mm, "AquaLens AI · " + clean(DISCLAIMER))
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=16 * mm, title=title, author="AquaLens AI")
    doc._footer = footer
    return doc


def _build(doc: SimpleDocTemplate, story: list) -> None:
    doc.build(story, onFirstPage=doc._footer, onLaterPages=doc._footer)


def _banner(title: str, subtitle: str) -> Table:
    t = Table([[Paragraph(f"<font color='white'><b>{escape(clean(title))}</b></font>", ParagraphStyle("bt", parent=BODY, fontSize=15, leading=19))],
               [Paragraph(f"<font color='#d5f0ee'>{escape(clean(subtitle))}</font>", ParagraphStyle("bs", parent=BODY, fontSize=8.5))]], colWidths=[180 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), TEAL), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (0, 0), 8), ("BOTTOMPADDING", (0, 1), (-1, 1), 8)]))
    return t


def _pill_cell(text: str, hex_color: str) -> Table:
    t = Table([[Paragraph(escape(clean(text)), CELL_C)]], colWidths=[28 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(hex_color)), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _img(content: bytes, width_mm: float = 42) -> RLImage | None:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as im:
            w, h = im.size
            im = im.convert("RGB")
            im.thumbnail((700, 700))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=80)
        buf.seek(0)
        return RLImage(buf, width=width_mm * mm, height=width_mm * mm * h / w)
    except Exception:
        return None


def assessment_pdf(result: WaterQualityAssessment, images: list[tuple[str, bytes]] | None = None, title: str | None = None) -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, "AquaLens assessment")
    when = result.assessed_at.astimezone().strftime("%d %b %Y, %H:%M %Z")
    story: list = [_banner("AquaLens AI · Water quality assessment", f"{title or result.sample_id} · assessed {when}"), Spacer(1, 6)]
    rep = result.agent
    if rep is None:
        story += [P(f"Score: {result.water_quality_index if result.water_quality_index is not None else NK} · Status: {result.water_quality_status}", H2), P("Reasoning", H2)]
        story += bullets(result.reasoning) + [P("Limitations", H2)] + bullets(result.limitations)
        _build(doc, story)
        return buf.getvalue()

    sc = rep.scores
    rating_hex = RATING_HEX.get(sc.rating, "#778196")
    score = Paragraph(f"<font color='{rating_hex}'>{sc.final_score if sc.final_score is not None else NK}</font>", BIG if sc.final_score is not None else ParagraphStyle("nkscore", parent=BIG, fontSize=14))
    summary = Table([[[score, P("out of 100" if sc.final_score is not None else "", SMALL)], _pill_cell((sc.rating or NK).upper(), rating_hex), P(rep.overall_inference)]], colWidths=[34 * mm, 34 * mm, 112 * mm])
    summary.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), .6, colors.HexColor("#d8e4e9")), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6fafb"))]))
    story += [summary, P(sc.calculation, SMALL)]

    story.append(P("Image inference", H1))
    applicable = getattr(rep, "image_applicable", True)
    if not applicable:
        story.append(P("Not Applicable. No image was provided; this assessment is based on the sensor readings only."))
    else:
        story.append(P(("Images show water. " if rep.image_validation.shows_water else "Images not suitable for assessment. ") + clean(rep.image_validation.details)))
        for i, o in enumerate(rep.image_observations or []):
            left = _img(images[i][1]) if images and i < len(images) else None
            text = [P(o.image, H2)] + bullets((o.visible_details or [])[:2]) + [P("May indicate: " + first_sentence(" ".join(o.possible_interpretation[:1])))]
            story.append(KeepTogether(Table([[left or "", text]], colWidths=[48 * mm, 132 * mm], style=[("VALIGN", (0, 0), (-1, -1), "TOP")])))
            story.append(Spacer(1, 4))

    story.append(P("Sensor inference", H1))
    s = result.sensor_summary
    has_sensors = bool(s) and any(v is not None for v in (s.turbidity_ntu, s.ph, s.tds_mg_l))
    story.append(P(getattr(rep, "sensor_inference", None) if has_sensors else NK))
    by = {a.sensor: a for a in rep.sensor_assessments}
    rows = [[P("Sensor", H2), P("Reading", H2), P("Inference", H2)]]
    for key, label, value, unit in (("turbidity", "Turbidity", s.turbidity_ntu if s else None, " NTU"), ("pH", "pH", s.ph if s else None, ""), ("TDS", "TDS", s.tds_mg_l if s else None, " mg/L")):
        a = by.get(key)
        rows.append([P(label), P(NK if value is None else f"{value:g}{unit}"), P(NK if value is None or a is None else first_sentence(a.reading_interpretation))])
    t = Table(rows, colWidths=[28 * mm, 32 * mm, 120 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4f6")), ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#d8e4e9")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(t)

    checks = getattr(rep, "contamination_checks", None)
    if checks:
        story.append(P("Contamination checklist", H1))
        rows = [[P("Item", H2), P("Status", H2), P("Evidence", H2)]]
        styles = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4f6")), ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#d8e4e9")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
        for n, c in enumerate(checks, start=1):
            label, hexc = CHECK_HEX[c.present]
            rows.append([P(c.item), Paragraph(escape(label), CELL_C), P(c.evidence if c.present is not None else "")])
            styles.append(("BACKGROUND", (1, n), (1, n), colors.HexColor(hexc)))
        t = Table(rows, colWidths=[55 * mm, 28 * mm, 97 * mm], repeatRows=1)
        t.setStyle(TableStyle(styles))
        story += [t, P("Red = present, green = not present, grey = Not Known. Indicators only, not confirmed contaminants.", SMALL)]

    story.append(P("Detailed assessment", H1))
    story.append(P("Image observations", H2))
    if not rep.image_observations:
        story.append(P("Not Applicable" if not applicable else NK))
    for o in rep.image_observations or []:
        story += [P(o.image, H2), P("What is visible:")] + bullets(o.visible_details) + [P("What it may indicate:")] + bullets(o.possible_interpretation)
        if o.uncertainties:
            story.append(P("Uncertainties: " + "; ".join(o.uncertainties), SMALL))
    story.append(P("Sensor assessments", H2))
    for key, label in (("turbidity", "Turbidity"), ("pH", "pH"), ("TDS", "TDS")):
        a = by.get(key)
        story.append(P(f"{label} · {NK if a is None else clean(a.value)}", H2))
        if a is None:
            story.append(P(f"{NK} (reading not provided)"))
            continue
        story += [P("What it measures: " + clean(a.what_it_measures)), P("This reading: " + clean(a.reading_interpretation)), P("Effect on assessment: " + clean(a.assessment_effect))]
        if a.limitations:
            story.append(P("Limitations: " + "; ".join(a.limitations), SMALL))
    story += [P("Score reasoning", H2), P(f"Image score ({clean(sc.image_score)}): " + clean(sc.image_score_reasoning)), P(f"Sensor score ({clean(sc.sensor_score)}): " + clean(sc.sensor_score_reasoning)), P("Limitations", H2)]
    story += bullets(result.limitations) + [Spacer(1, 6), P(DISCLAIMER, SMALL)]
    _build(doc, story)
    return buf.getvalue()


def _fig_png(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf


def _score_chart(df: pd.DataFrame, bodies: list[str], window: str):
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for lo, hi, c in [(0, 20, "#f4c2c7"), (20, 40, "#f8d3bd"), (40, 60, "#fbe6a8"), (60, 80, "#c2eae4"), (80, 100, "#b9e7c2")]:
        ax.axhspan(lo, hi, color=c, alpha=.35, lw=0)
    for b in bodies:
        g = df[df["water_body"] == b].sort_values("time")
        if g.empty:
            continue
        ax.plot(g["time"], rolling_mean(g, "wqi", window), color=body_color(b), lw=2, label=b)
        tl = trend_line(g)
        ax.plot(tl["time"], tl["trend"], color=body_color(b), lw=1, ls="--")
        live = g[g["source"] != "Demo history"]
        if not live.empty:
            ax.scatter(live["time"], live["wqi"], color=body_color(b), marker="*", s=70, edgecolors="white", zorder=5)
    ax.set_ylim(0, 100)
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_ylabel("Score (0-100)")
    ax.grid(color="#eef3f5")
    ax.legend(loc="lower left", ncol=3, fontsize=7, frameon=False)
    return fig


def _sensor_charts(df: pd.DataFrame, bodies: list[str], window: str):
    fig, axes = plt.subplots(1, 3, figsize=(9, 2.4))
    for ax, field, label in zip(axes, ["turbidity_ntu", "ph", "tds_mg_l"], ["Turbidity (NTU)", "pH", "TDS (mg/L)"]):
        for b in bodies:
            g = df[df["water_body"] == b].sort_values("time")
            if not g.empty and g[field].notna().any():
                ax.plot(g["time"], rolling_mean(g, field, window), color=body_color(b), lw=1.5)
        ax.set_title(label, fontsize=8)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.tick_params(labelsize=6)
        ax.grid(color="#eef3f5")
    fig.tight_layout()
    return fig


def trends_pdf(df: pd.DataFrame, summary: pd.DataFrame, bodies: list[str], years: tuple[int, int], window: str = "182D") -> bytes:
    buf = io.BytesIO()
    doc = _doc(buf, "AquaLens trends")
    story: list = [_banner("AquaLens Trends", f"{', '.join(bodies)} · {years[0]}-{years[1]} · generated {datetime.now():%d %b %Y, %H:%M}"), Spacer(1, 6)]
    rows = [[P(h, H2) for h in ("Water body", "Latest score", "Rating", "Change", "Slope / year", "Readings")]]
    styles = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4f6")), ("GRID", (0, 0), (-1, -1), .4, colors.HexColor("#d8e4e9")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]
    for n, (body, r) in enumerate(summary.iterrows(), start=1):
        latest = int(round(r["latest_year_avg"]))
        rating = rating_for(latest)
        rows.append([P(body), P(str(latest)), Paragraph(escape(rating), CELL_C), P(f"{r['change']:+.1f}"), P(f"{r['slope_per_year']:+.2f}"), P(str(int(r["readings"])))])
        styles.append(("BACKGROUND", (2, n), (2, n), colors.HexColor(RATING_HEX[rating])))
    t = Table(rows, colWidths=[52 * mm, 26 * mm, 28 * mm, 24 * mm, 26 * mm, 24 * mm], repeatRows=1)
    t.setStyle(TableStyle(styles))
    story += [P("Summary", H1), t]
    declining = int((summary["slope_per_year"] < 0).sum())
    story.append(P(f"{declining} of {len(summary)} selected water bodies show a declining trend.", SMALL))

    story += [P("Score over time", H1), RLImage(_fig_png(_score_chart(df, bodies, window)), width=180 * mm, height=180 * mm * 3.4 / 9)]
    story.append(P("Solid line: rolling average. Dashed line: linear trend. Stars: assessments run in this app. Bands: Terrible, Poor, Fair, Good, Very good.", SMALL))

    pivot = df.assign(year=df["time"].dt.year).pivot_table(index="water_body", columns="year", values="wqi", aggfunc="mean")
    if not pivot.empty:
        header = [P("Water body", H2)] + [P(str(y), H2) for y in pivot.columns]
        rows, styles = [header], [("GRID", (0, 0), (-1, -1), .4, colors.white), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4f6"))]
        for n, (body, r) in enumerate(pivot.iterrows(), start=1):
            row = [P(body)]
            for k, v in enumerate(r, start=1):
                row.append(Paragraph("Not Known" if pd.isna(v) else str(int(round(v))), CELL_C))
                styles.append(("BACKGROUND", (k, n), (k, n), colors.HexColor("#778196" if pd.isna(v) else RATING_HEX[rating_for(int(round(v)))])))
            rows.append(row)
        t = Table(rows, colWidths=[52 * mm] + [min(20 * mm, 128 * mm / max(len(pivot.columns), 1))] * len(pivot.columns))
        t.setStyle(TableStyle(styles))
        story += [P("Yearly average score", H1), t]

    story += [P("Sensor trends", H1), RLImage(_fig_png(_sensor_charts(df, bodies, window)), width=180 * mm, height=180 * mm * 2.4 / 9)]
    story.append(P("Lines are rolling averages; readings that were not provided (Not Known) are skipped.", SMALL))

    recent = df.sort_values("time", ascending=False).head(20)
    rows = [[P(h, H2) for h in ("Water body", "Time", "Score", "Rating", "Turbidity", "pH", "TDS", "Source")]]
    fmt = lambda v: NK if pd.isna(v) else f"{v:g}"
    for _, r in recent.iterrows():
        rows.append([P(r["water_body"], SMALL), P(f"{r['time']:%Y-%m-%d %H:%M}", SMALL), P(str(int(r["wqi"])), SMALL), P(rating_for(int(r["wqi"])), SMALL),
                     P(fmt(r["turbidity_ntu"]), SMALL), P(fmt(r["ph"]), SMALL), P(fmt(r["tds_mg_l"]), SMALL), P(r["source"], SMALL)])
    t = Table(rows, colWidths=[32 * mm, 26 * mm, 13 * mm, 18 * mm, 20 * mm, 17 * mm, 17 * mm, 37 * mm], repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4f6")), ("GRID", (0, 0), (-1, -1), .3, colors.HexColor("#d8e4e9"))]))
    story += [P("Most recent readings", H1), t, Spacer(1, 6),
              P("The multi-year history for the demo water bodies is synthetic (generated for demonstration, not measured). " + DISCLAIMER, SMALL)]
    _build(doc, story)
    return buf.getvalue()
