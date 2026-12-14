import pandas as pd

from aqualens.report import assessment_pdf, trends_pdf
from aqualens.schemas import (AgentReport, AgentScores, ContaminationCheck, ImageObservation, ImageValidation, SensorAssessment, Sensors,
                              WaterQualityAssessment)
from aqualens.trends import body_summary, generate_demo_history
from datetime import datetime, timezone


def make(applicable=True):
    rep = AgentReport(image_validation=ImageValidation(shows_water=applicable, details="Lake visible \u2019s"),
                      image_observations=[ImageObservation(image="Image 1", visible_details=["Brown water <b>"], possible_interpretation=["Sediment. More."], uncertainties=["glare"])] if applicable else [],
                      sensor_assessments=[SensorAssessment(sensor="pH", value="7.2", what_it_measures="Acidity", reading_interpretation="Near neutral.", assessment_effect="ok", limitations=[])],
                      scores=AgentScores(image_score=50 if applicable else None, image_score_reasoning="r", sensor_score=60, sensor_score_reasoning="s", final_score=55, rating="Fair", calculation="calc"),
                      sensor_inference="fine", overall_inference="Moderate.", limitations=["l"], image_applicable=applicable,
                      contamination_checks=[ContaminationCheck(item="Mud / sediment", source="image", present=True, evidence="brown"), ContaminationCheck(item="Abnormal pH", source="sensor", present=None, evidence=None)])
    return WaterQualityAssessment(sample_id="s1", assessment_status="screening_only", water_quality_index=55, water_quality_status="Fair", reasoning=["r"], observations=[],
                                  sensor_summary=Sensors(ph=7.2), limitations=["l"], rubric_version="agent-v1", assessed_at=datetime.now(timezone.utc), agent=rep)


def test_assessment_pdf_variants():
    for applicable in (True, False):
        assert assessment_pdf(make(applicable), []).startswith(b"%PDF")


def test_trends_pdf():
    demo = generate_demo_history(end="2018-01-01")
    demo["source"] = "Demo history"
    demo["status"] = "Fair"
    bodies = sorted(demo["water_body"].unique())
    assert trends_pdf(demo, body_summary(demo).set_index("water_body"), bodies, (2016, 2018)).startswith(b"%PDF")
