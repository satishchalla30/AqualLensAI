"""Water-quality awareness agent: prompt in AgentPrompt.md, structured output in schemas.AgentReport."""
from __future__ import annotations

import base64
import os
from datetime import datetime, timezone
from pathlib import Path

from openai import OpenAI

from .schemas import AgentReport, ContaminationCheck, SensorInput, Sensors, WaterQualityAssessment, rating_for, status_for_score

PROMPT_FILE = Path(__file__).resolve().parent.parent / "AgentPrompt.md"
PROMPT_SUFFIX = """

### Additional rules for this deployment
- Images are labelled "Image 1", "Image 2", ... in the order supplied; use those labels in `image_observations`.
- Return one `sensor_assessments` entry for each sensor that was provided, and none for sensors that were not provided. Never infer missing values.
- Also return `sensor_inference`: a short high-level summary (2-4 sentences) of what the provided sensor readings together suggest about the water, without inventing missing values; `null` if no sensor readings were provided.
- If no images were supplied, the image assessment is not applicable: return `image_observations` as an empty list, `image_score` as `null`, and assess from the sensor readings only.
- Also return `contamination_checks`: exactly one entry for each of these items, in this order. Image items (source \"image\"): Solid waste / garbage; Mud / sediment; Algae / green growth; Foam / soap; Oil / sheen; Discolouration. Sensor items (source \"sensor\"): High turbidity; Abnormal pH; High dissolved solids (TDS). Set `present` to true only when the evidence clearly shows it, false when the evidence shows it is absent, and `null` when it cannot be judged or the input was not provided. Give a one-sentence `evidence`. Use cautious wording; never claim a specific chemical or pathogen.
- Do not report confidence levels. Only state a conclusion when you are confident in it; when you are not, do not conclude: describe what is unclear and use `null` or \"Not Known\".
- Use `null` (not guesses) for anything that is not clear or not available.
- Any operator-reported cues are unverified; use them only to guide attention and confirm or contradict them from the images."""
IMAGE_CHECKS = ["Solid waste / garbage", "Mud / sediment", "Algae / green growth", "Foam / soap", "Oil / sheen", "Discolouration"]
SENSOR_CHECKS = ["High turbidity", "Abnormal pH", "High dissolved solids (TDS)"]
LIMITATIONS = [
    "This is an informational assessment of apparent condition, not a drinking-water safety, recreational-safety or regulatory determination.",
    "Images can describe visible appearance but cannot confirm chemical identity, concentration or microbiological hazards.",
]


def load_instructions() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8") + PROMPT_SUFFIX


def sensor_lines(s: Sensors) -> str:
    f = lambda name, v, unit: f"- {name}: {v:g}{unit}" if v is not None else f"- {name}: not provided"
    return "\n".join([f("Turbidity", s.turbidity_ntu, " NTU"), f("pH", s.ph, ""), f("TDS", s.tds_mg_l, " mg/L")])


def run_agent(sensor_data: SensorInput, images: list[tuple[str, bytes]], api_key: str | None = None, reported_cues: list[str] | None = None) -> AgentReport:
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured. Add it to your environment or Streamlit secrets.")
    text = "Sensor readings (use only these):\n" + sensor_lines(sensor_data.sensors)
    if not images:
        text += "\nNo images were supplied: assess from the sensor readings only."
    if reported_cues:
        text += f"\nOperator-reported cues (unverified): {', '.join(reported_cues)}."
    content: list[dict[str, str]] = [{"type": "input_text", "text": text}]
    for index, (name, data) in enumerate(images, start=1):
        mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        content.extend([
            {"type": "input_text", "text": f"Image {index} (file: {name})"},
            {"type": "input_image", "image_url": f"data:{mime};base64," + base64.b64encode(data).decode("ascii"), "detail": "auto"},
        ])
    client = OpenAI(api_key=api_key, timeout=90.0, max_retries=2)
    response = client.responses.parse(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        input=[{"role": "system", "content": load_instructions()}, {"role": "user", "content": content}],
        text_format=AgentReport,
        store=False,
    )
    if response.output_parsed is None:
        raise RuntimeError("The agent did not return a complete structured assessment.")
    return response.output_parsed


def normalize_checks(report: AgentReport, sensors: Sensors, has_images: bool) -> AgentReport:
    """Make the contamination checklist complete and consistent with the inputs actually provided."""
    got = {c.item: c for c in report.contamination_checks}
    sensor_given = {"High turbidity": sensors.turbidity_ntu, "Abnormal pH": sensors.ph, "High dissolved solids (TDS)": sensors.tds_mg_l}
    checks = []
    for item, source in [(i, "image") for i in IMAGE_CHECKS] + [(i, "sensor") for i in SENSOR_CHECKS]:
        c = got.get(item) or ContaminationCheck(item=item, source=source, present=None, evidence=None)
        c.source = source
        if (source == "image" and (not has_images or not report.image_validation.shows_water)) or (source == "sensor" and sensor_given[item] is None):
            c.present, c.evidence = None, None
        checks.append(c)
    report.contamination_checks = checks
    return report


def finalize_scores(report: AgentReport, sensors: Sensors, has_images: bool = True) -> AgentReport:
    """Recompute scores deterministically so the final score and rating never depend on model arithmetic."""
    sc, clamp = report.scores, lambda v: None if v is None else max(0, min(100, int(round(v))))
    if not has_images:
        report.image_applicable = False
        report.image_validation.shows_water = False
        report.image_validation.details = "Not Applicable: no image was provided."
        report.image_observations = []
        sc.image_score = None
        sc.image_score_reasoning = "Not Applicable: no image was provided."
        sc.sensor_score = None if all(v is None for v in (sensors.turbidity_ntu, sensors.ph, sensors.tds_mg_l)) else clamp(sc.sensor_score)
        sc.final_score = sc.sensor_score
        sc.rating = rating_for(sc.final_score) if sc.final_score is not None else None
        sc.calculation = f"Final score = sensor score = {sc.final_score} (based on sensor readings only; image not applicable)." if sc.final_score is not None else "Not calculated: no image and no usable sensor readings."
        return report
    if not report.image_validation.shows_water:
        sc.image_score = sc.sensor_score = sc.final_score = sc.rating = None
        sc.calculation = "Not calculated: the images do not show water clearly enough to assess."
        return report
    sc.image_score, sc.sensor_score = clamp(sc.image_score), clamp(sc.sensor_score)
    if all(v is None for v in (sensors.turbidity_ntu, sensors.ph, sensors.tds_mg_l)):
        sc.sensor_score = None
    if sc.image_score is None:
        sc.final_score = sc.rating = None
        sc.calculation = "Not calculated: no image score was available."
    elif sc.sensor_score is None:
        sc.final_score = sc.image_score
        sc.calculation = f"Final score = image score = {sc.image_score} (based on images only; no usable sensor score)."
    else:
        sc.final_score = round(0.5 * sc.image_score + 0.5 * sc.sensor_score)
        sc.calculation = f"Final score = 0.5 x {sc.image_score} (image) + 0.5 x {sc.sensor_score} (sensor) = {sc.final_score}."
    sc.rating = rating_for(sc.final_score) if sc.final_score is not None else None
    return report


def assess_with_agent(sensor_data: SensorInput, images: list[tuple[str, bytes]], api_key: str | None = None, reported_cues: list[str] | None = None) -> WaterQualityAssessment:
    report = finalize_scores(run_agent(sensor_data, images, api_key, reported_cues), sensor_data.sensors, has_images=bool(images))
    normalize_checks(report, sensor_data.sensors, bool(images))
    final = report.scores.final_score
    return WaterQualityAssessment(
        sample_id=sensor_data.sample_id or f"sample-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        assessment_status="screening_only" if final is not None else "insufficient_data",
        water_quality_index=final,
        water_quality_status=status_for_score(final) if final is not None else "Insufficient Data",
        reasoning=[x for x in (report.overall_inference, report.scores.calculation) if x] or ["Not Known"],
        observations=[],
        sensor_summary=sensor_data.sensors,
        limitations=list(dict.fromkeys(LIMITATIONS + report.limitations)),
        rubric_version="agent-v1",
        assessed_at=datetime.now(timezone.utc),
        agent=report,
    )
