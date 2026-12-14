"""Deterministic sensor/image cross-checks, risk level and inference text. Indicators only, never confirmed chemistry."""
from __future__ import annotations

from .schemas import Driver, Finding, Inference, RiskLevel, Sensors, VisionFinding

CATEGORIES = ["Solid waste", "Mud / sediment", "Oil / grease", "Soap / foam", "Algae / organic", "Discolouration", "Sewage-like", "Chemical-suspect"]
LAB_TESTS = {
    "Oil / grease": "oil & grease",
    "Soap / foam": "surfactants (MBAS)",
    "Sewage-like": "BOD/COD and coliform",
    "Chemical-suspect": "heavy metals and targeted chemical screening",
    "Algae / organic": "nutrients and chlorophyll-a",
}
_STATE_RANK = {"Absent": 0, "Possible": 1, "Present": 2}


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def _ph_off(s: Sensors) -> bool:
    return s.ph is not None and not 6.5 <= s.ph <= 8.5


def _gt(value: float | None, limit: float) -> bool:
    return value is not None and value > limit


def build_findings(vision: list[VisionFinding], sensors: Sensors) -> list[Finding]:
    best: dict[str, VisionFinding] = {}
    for f in vision:
        cur = best.get(f.category)
        if cur is None or (_STATE_RANK[f.state], f.severity) > (_STATE_RANK[cur.state], cur.severity):
            best[f.category] = f
    g = lambda label, v, unit="": f"{label} {v:g}{unit}" if v is not None else f"{label} not known"
    turb, tds, ph = g("Turbidity", sensors.turbidity_ntu, " NTU"), g("TDS", sensors.tds_mg_l, " mg/L"), g("pH", sensors.ph)
    out: dict[str, Finding] = {}
    for cat in CATEGORIES[:-1]:
        v = best.get(cat)
        f = Finding(category=cat, state="Absent", severity=0, confidence=90, coverage_pct=0, evidence="Not visible in the supplied images.") if v is None else Finding(**v.model_dump())
        f.confidence, f.coverage_pct = _clamp(f.confidence, 0, 100), _clamp(f.coverage_pct, 0, 100)
        if f.state == "Absent":
            f.severity, f.coverage_pct = 0, 0
        elif f.severity == 0:
            f.severity = 1
        out[cat] = f
    present = lambda c: out[c].state != "Absent"
    mud = out["Mud / sediment"]
    if present("Mud / sediment") and _gt(sensors.turbidity_ntu, 10):
        mud.sensor_evidence.append(turb)
    elif not present("Mud / sediment") and _gt(sensors.turbidity_ntu, 50):
        mud.state, mud.severity, mud.confidence = "Possible", 1, 50
        mud.evidence = "Sensor turbidity is high but the images show no clear sediment; check the photo angle and lighting."
        mud.sensor_evidence.append(turb)
    if present("Soap / foam") and _gt(sensors.tds_mg_l, 600):
        out["Soap / foam"].sensor_evidence.append(tds)
    if present("Discolouration") and _ph_off(sensors):
        out["Discolouration"].sensor_evidence.append(ph)
    if present("Sewage-like") and _gt(sensors.tds_mg_l, 600):
        out["Sewage-like"].sensor_evidence.append(tds)
    triggers = ([ph] if _ph_off(sensors) else []) + ([tds] if _gt(sensors.tds_mg_l, 1000) else [])
    if triggers and any(present(c) for c in ("Discolouration", "Oil / grease", "Soap / foam")):
        out["Chemical-suspect"] = Finding(
            category="Chemical-suspect", state="Possible", severity=2 if len(triggers) > 1 else 1, confidence=35, coverage_pct=0,
            evidence="Sensor deviations combined with visual cues may point to chemical input; needs lab confirmation.", sensor_evidence=triggers,
        )
    else:
        out["Chemical-suspect"] = Finding(
            category="Chemical-suspect", state="Absent", severity=0, confidence=90, coverage_pct=0,
            evidence="No combined sensor and visual pattern suggesting chemical input (not testable with these sensors).",
        )
    return [out[c] for c in CATEGORIES]


def risk_level(findings: list[Finding]) -> RiskLevel:
    points = sum(f.severity * (1 if f.state == "Present" else .5 if f.state == "Possible" else 0) for f in findings)
    if points >= 5 or any(f.state == "Present" and f.severity == 3 for f in findings):
        return "High"
    return "Moderate" if points >= 2 else "Low"


def _band(value: float, bands: list[tuple[float, str]], top: str) -> str:
    return next((label for limit, label in bands if value <= limit), top)


def build_inference(findings: list[Finding], sensors: Sensors, summary: str, status: str, score: int | None, risk: RiskLevel) -> Inference:
    detected = [f for f in findings if f.state != "Absent"]
    detected.sort(key=lambda f: (f.state == "Present", f.severity, f.confidence), reverse=True)
    by = {f.category: f for f in findings}
    parts = []
    if sensors.turbidity_ntu is None:
        parts.append("Turbidity Not Known")
    else:
        parts.append(f"Turbidity {sensors.turbidity_ntu:g} NTU ({_band(sensors.turbidity_ntu, [(1, 'very low'), (5, 'low'), (10, 'moderate'), (50, 'high')], 'very high')})")
    if sensors.ph is None:
        parts.append("pH Not Known")
    else:
        parts.append(f"pH {sensors.ph:g} ({'within the typical 6.5-8.5 range' if not _ph_off(sensors) else 'acidic' if sensors.ph < 6.5 else 'alkaline'})")
    if sensors.tds_mg_l is None:
        parts.append("TDS Not Known")
    else:
        parts.append(f"TDS {sensors.tds_mg_l:g} mg/L ({_band(sensors.tds_mg_l, [(300, 'low'), (600, 'moderate'), (1000, 'elevated'), (2000, 'high')], 'very high')})")
    sensor_line = ", ".join(parts) + "."

    suggests: list[str] = []
    mud = by["Mud / sediment"]
    if mud.state != "Absent" and mud.sensor_evidence:
        suggests.append(f"Sediment is supported by both the image and the sensor turbidity of {sensors.turbidity_ntu:g} NTU.")
    elif mud.state != "Absent":
        suggests.append("Sediment appears in the image but turbidity is not clearly elevated; confirm with another reading.")
    elif _gt(sensors.turbidity_ntu, 50):
        suggests.append(f"Sensor turbidity of {sensors.turbidity_ntu:g} NTU is high but sediment is not clear in the image.")
    if by["Solid waste"].state != "Absent":
        suggests.append("Visible solid waste is a physical contamination indicator; sensors cannot measure it.")
    if by["Soap / foam"].state != "Absent":
        suggests.append("Foam" + (f" together with TDS of {sensors.tds_mg_l:g} mg/L" if by["Soap / foam"].sensor_evidence else "") + " may indicate detergent or effluent load (unconfirmed).")
    if by["Discolouration"].state != "Absent" and by["Discolouration"].sensor_evidence:
        suggests.append(f"Discolouration with pH {sensors.ph:g} may indicate organic or industrial input (unconfirmed).")
    if by["Oil / grease"].state != "Absent":
        suggests.append("An oil-like sheen is a visual cue only; these sensors cannot detect oil.")
    if by["Chemical-suspect"].state != "Absent":
        suggests.append("Sensor deviations plus visual cues justify laboratory screening for chemical contamination.")
    if not suggests:
        suggests.append("No strong visual or sensor indicators of contamination were found; this does not establish safety.")

    drivers = [Driver(title=f.category, detail=f.evidence + (f" ({'; '.join(f.sensor_evidence)})" if f.sensor_evidence else ""), severity=f.severity) for f in detected[:3]]

    steps = ["Do not use for drinking or body contact without treatment and laboratory confirmation."] if risk != "Low" or (score is not None and score < 50) else ["Routine monitoring is reasonable; confirm with laboratory tests before relying on this result."]
    tests = [LAB_TESTS[f.category] for f in detected if f.category in LAB_TESTS]
    if tests:
        steps.append("Lab tests to consider: " + ", ".join(dict.fromkeys(tests)) + ".")
    if risk != "Low":
        steps.append("Re-sample upstream and downstream to locate the source.")
    steps.append("Capture a second photo set in daylight, including a close-up of the water surface.")

    names = ", ".join([f.category.lower() for f in detected if f.category != "Chemical-suspect"][:3])
    verdict = (f"Sensors rate this sample {status} ({score}/100) and" if score is not None else "The sensor-based water quality rating is Not Known (sensor readings missing); based on the image alone,") + f" the contamination risk is {risk}."
    verdict += f" Main indicators: {names}." if names else " No distinct contamination indicators were found in the images."
    return Inference(verdict=verdict, seen=summary, sensors=sensor_line, suggests=suggests, drivers=drivers, next_steps=steps)
