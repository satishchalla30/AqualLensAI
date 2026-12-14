from __future__ import annotations

import base64
import json
import os
from datetime import datetime, timezone

from openai import OpenAI

from .insights import build_findings, build_inference, risk_level
from .schemas import Observation, SensorInput, VisionAnalysis, WaterQualityAssessment
from .wqi import RUBRIC_VERSION, calculate_wqi

SYSTEM_PROMPT = """You inspect photos of water bodies for visible appearance only. Report visible cues such as apparent cloudiness, sediment, algae-like material, floating debris, foam, or an oil-like sheen. Do not identify or claim the presence of chemicals, pathogens, or safety based on appearance. If uncertain, state that. Return only the requested structured fields. Keep observations concise and cite the supplied image label in evidence.

Also return one finding for each of these categories: "Solid waste", "Mud / sediment", "Oil / grease", "Soap / foam", "Algae / organic", "Discolouration", "Sewage-like". Do not return "Chemical-suspect". For each finding set:
- state: "Present" only when clearly visible, "Possible" when uncertain (use this for oil sheen, soap/foam and sewage-like cues unless unmistakable), otherwise "Absent".
- severity: 0 none, 1 low, 2 moderate, 3 high (0 when Absent).
- confidence: 0-100 confidence in your visual judgement.
- coverage_pct: 0-100 approximate share of the frame affected (0 when Absent).
- evidence: one short sentence citing the image label; describe appearance only, never name chemicals as present."""

LIMITATIONS = [
    "This screening result is not a drinking-water safety determination or regulatory compliance result.",
    "Images can describe visible appearance but cannot confirm chemical identity or concentration.",
    "The provisional WQI rubric has not been validated by domain experts and should not guide consequential decisions.",
    "Turbidity, pH, and TDS do not detect microbiological hazards or all regulated contaminants.",
]


def analyze_images(
    sensor_data: SensorInput,
    images: list[tuple[str, bytes]],
    api_key: str | None = None,
    reported_cues: list[str] | None = None,
) -> VisionAnalysis:
    api_key = api_key or os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured. Add it to your environment or Streamlit secrets.")
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    content: list[dict[str, str]] = [{
        "type": "input_text",
        "text": "Analyze the visible appearance in each attached image. Sensor context (do not infer unmeasured contaminants): "
        + (json.dumps({k: v for k, v in sensor_data.sensors.model_dump().items() if v is not None}, ensure_ascii=False) or "none") + " (readings not listed were not provided)"
        + (f". The field operator reported these cues (unverified; use only to guide attention and confirm or contradict them from the images): {', '.join(reported_cues)}." if reported_cues else ""),
    }]
    for index, (name, data) in enumerate(images, start=1):
        mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
        data_url = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
        content.extend([
            {"type": "input_text", "text": f"Image {index}: {name}"},
            {"type": "input_image", "image_url": data_url, "detail": "low"},
        ])

    client = OpenAI(api_key=api_key, timeout=60.0, max_retries=2)
    response = client.responses.parse(
        model=model,
        input=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": content},
        ],
        text_format=VisionAnalysis,
        store=False,
    )
    if response.output_parsed is None:
        raise RuntimeError("The model did not return a complete structured image assessment.")
    return response.output_parsed


def assess(
    sensor_data: SensorInput,
    images: list[tuple[str, bytes]],
    api_key: str | None = None,
    reported_cues: list[str] | None = None,
) -> WaterQualityAssessment:
    score = calculate_wqi(sensor_data.sensors)
    vision = analyze_images(sensor_data, images, api_key=api_key, reported_cues=reported_cues)
    findings = build_findings(vision.findings, sensor_data.sensors)
    risk = risk_level(findings)
    inference = build_inference(findings, sensor_data.sensors, vision.summary, score.status, score.index, risk)
    reasoning = score.explanation + [vision.summary]
    if sensor_data.captured_at is None:
        reasoning.append("No capture timestamp was provided; assessment time is used for history ordering.")
    return WaterQualityAssessment(
        sample_id=sensor_data.sample_id or f"sample-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        assessment_status="screening_only" if score.index is not None else "insufficient_data",
        water_quality_index=score.index,
        water_quality_status=score.status,  # deterministic code, not model-generated
        reasoning=reasoning,
        observations=vision.observations,
        sensor_summary=sensor_data.sensors,
        limitations=list(dict.fromkeys(LIMITATIONS + vision.limitations)),
        rubric_version=RUBRIC_VERSION,
        assessed_at=datetime.now(timezone.utc),
        findings=findings,
        risk_level=risk,
        inference=inference,
    )
