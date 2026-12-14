from unittest.mock import patch

from aqualens.assessment import assess
from aqualens.insights import build_findings, risk_level
from aqualens.schemas import SensorInput, VisionAnalysis, VisionFinding, WaterQualityAssessment

SENSORS = {"sample_id": "t1", "sensors": {"turbidity_ntu": 60, "ph": 5.8, "tds_mg_l": 1500}}


def vf(category, state, severity=2, confidence=80, coverage=10):
    return VisionFinding(category=category, state=state, severity=severity, confidence=confidence, coverage_pct=coverage, evidence="e")


def vision():
    return VisionAnalysis(
        observations=[], summary="Brown water with foam.", limitations=[],
        findings=[vf("Mud / sediment", "Present", 3, 91, 65), vf("Soap / foam", "Possible", 1, 50, 6), vf("Solid waste", "Present")],
    )


def test_findings_cover_all_categories_and_cross_checks():
    data = SensorInput.model_validate(SENSORS)
    findings = build_findings(vision().findings, data.sensors)
    assert len(findings) == 8
    by = {f.category: f for f in findings}
    assert "Turbidity 60 NTU" in by["Mud / sediment"].sensor_evidence
    assert "TDS 1500 mg/L" in by["Soap / foam"].sensor_evidence
    assert by["Oil / grease"].state == "Absent" and by["Oil / grease"].severity == 0
    assert by["Chemical-suspect"].state == "Possible"
    assert risk_level(findings) == "High"


def test_clean_sample_is_low_risk():
    data = SensorInput.model_validate({"sensors": {"turbidity_ntu": 0.8, "ph": 7.2, "tds_mg_l": 250}})
    findings = build_findings([], data.sensors)
    assert risk_level(findings) == "Low"
    assert all(f.state == "Absent" for f in findings)


def test_assess_includes_inference_and_roundtrips():
    with patch("aqualens.assessment.analyze_images", return_value=vision()):
        result = assess(SensorInput.model_validate(SENSORS), [])
    assert result.risk_level == "High" and result.inference and len(result.findings) == 8
    assert any("turbidity" in s.lower() for s in result.inference.suggests)
    WaterQualityAssessment.model_validate_json(result.model_dump_json())


def test_legacy_payload_without_findings_still_validates():
    with patch("aqualens.assessment.analyze_images", return_value=vision()):
        payload = assess(SensorInput.model_validate(SENSORS), []).model_dump(mode="json")
    for key in ("findings", "risk_level", "inference"):
        payload.pop(key)
    assert WaterQualityAssessment.model_validate(payload).inference is None


def test_image_only_assessment_marks_sensors_not_known():
    from aqualens.insights import build_findings, build_inference, risk_level
    from aqualens.schemas import Sensors, VisionFinding
    from aqualens.wqi import calculate_wqi
    s = Sensors()
    score = calculate_wqi(s)
    assert score.index is None and score.status == "Insufficient Data"
    findings = build_findings([VisionFinding(category="Mud / sediment", state="Present", severity=2, confidence=80, coverage_pct=30, evidence="muddy")], s)
    inf = build_inference(findings, s, "summary", score.status, score.index, risk_level(findings))
    assert "Turbidity Not Known" in inf.sensors and "Not Known" in inf.verdict


def _report(shows=True, image=70, sensor=None):
    from aqualens.schemas import AgentReport, AgentScores, ImageValidation
    return AgentReport(image_validation=ImageValidation(shows_water=shows, details="d"), image_observations=[], sensor_assessments=[],
                       scores=AgentScores(image_score=image, image_score_reasoning=None, sensor_score=sensor, sensor_score_reasoning=None, final_score=99, rating=None, calculation=None),
                       overall_inference=None, limitations=[])


def test_agent_final_score_is_recomputed():
    from aqualens.agent import finalize_scores
    from aqualens.schemas import Sensors
    r = finalize_scores(_report(image=70, sensor=50), Sensors(turbidity_ntu=3, ph=7, tds_mg_l=200)).scores
    assert (r.final_score, r.rating) == (60, "Good")
    r = finalize_scores(_report(image=70, sensor=50), Sensors()).scores
    assert (r.sensor_score, r.final_score) == (None, 70)
    r = finalize_scores(_report(shows=False), Sensors()).scores
    assert r.final_score is None and r.rating is None


def test_agent_sensor_only_scoring():
    from aqualens.agent import finalize_scores
    from aqualens.schemas import Sensors
    r = finalize_scores(_report(image=70, sensor=64), Sensors(ph=7), has_images=False)
    assert r.image_applicable is False and r.scores.image_score is None and r.scores.final_score == 64 and r.scores.rating == "Good"


def test_checklist_is_complete_and_respects_missing_inputs():
    from aqualens.agent import IMAGE_CHECKS, SENSOR_CHECKS, normalize_checks
    from aqualens.schemas import ContaminationCheck, Sensors
    rep = _report()
    rep.contamination_checks = [ContaminationCheck(item="Mud / sediment", source="image", present=True, evidence="brown"),
                                ContaminationCheck(item="High turbidity", source="sensor", present=True, evidence="x")]
    normalize_checks(rep, Sensors(ph=7.0), has_images=True)
    by = {c.item: c for c in rep.contamination_checks}
    assert len(rep.contamination_checks) == len(IMAGE_CHECKS) + len(SENSOR_CHECKS)
    assert by["Mud / sediment"].present is True and by["Foam / soap"].present is None
    assert by["High turbidity"].present is None and by["High turbidity"].evidence is None
    normalize_checks(rep, Sensors(ph=7.0), has_images=False)
    assert all(c.present is None for c in rep.contamination_checks if c.source == "image")
