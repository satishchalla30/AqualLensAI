import datetime as d

from aqualens import history


def test_delete_and_no_reseed(tmp_path):
    db = tmp_path / "t.db"
    seeds = [{"body": "S", "location": None, "captured_at": d.datetime.now(), "turbidity": 1, "ph": 7, "tds": 100, "image": b"x", "image_name": "a.jpg"}]
    history.seed_entries_if_empty(seeds, db)
    history.seed_entries_if_empty(seeds, db)
    rows = history.load_entries(db)
    assert len(rows) == 1
    history.delete_entry(rows[0]["id"], db)
    history.seed_entries_if_empty(seeds, db)
    assert history.load_entries(db) == []


def test_assessments_saved_by_type_and_deleted_with_entry(tmp_path):
    from datetime import datetime, timezone

    from aqualens.schemas import AgentReport, AgentScores, ImageValidation, Sensors, WaterQualityAssessment

    db = tmp_path / "t.db"
    eid = history.save_entry("C", None, d.datetime.now(), None, None, None, b"x", "a.jpg", db_path=db)

    def make(sample, image, sensor, applicable=True):
        rep = AgentReport(image_validation=ImageValidation(shows_water=True, details="d"), image_observations=[], sensor_assessments=[],
                          scores=AgentScores(image_score=image, image_score_reasoning=None, sensor_score=sensor, sensor_score_reasoning=None, final_score=60, rating="Good", calculation=None),
                          overall_inference=None, limitations=[], image_applicable=applicable)
        return WaterQualityAssessment(sample_id=sample, assessment_status="screening_only", water_quality_index=60, water_quality_status="Fair", reasoning=["r"], observations=[],
                                      sensor_summary=Sensors(), limitations=["l"], rubric_version="agent-v1", assessed_at=datetime.now(timezone.utc), agent=rep)

    history.save_assessment(make("s1", 60, None), None, "C", db_path=db, entry_id=eid)
    history.save_assessment(make("s2", None, 60, applicable=False), None, "C", db_path=db)
    df = history.load_history(db)
    assert dict(zip(df["sample_id"], df["assessment_type"])) == {"s1": "Image only", "s2": "Sensor only"}
    history.delete_entry(eid, db)
    assert list(history.load_history(db)["sample_id"]) == ["s2"]
