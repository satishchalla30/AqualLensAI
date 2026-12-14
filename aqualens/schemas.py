from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Sensors(BaseModel):
    model_config = ConfigDict(extra="forbid")

    turbidity_ntu: float | None = Field(default=None, ge=0, le=100_000)
    ph: float | None = Field(default=None, ge=0, le=14)
    tds_mg_l: float | None = Field(default=None, ge=0, le=1_000_000)

    @property
    def complete(self) -> bool:
        return None not in (self.turbidity_ntu, self.ph, self.tds_mg_l)


class SensorInput(BaseModel):
    model_config = ConfigDict(extra="allow")

    sample_id: str = Field(default="", max_length=120)
    captured_at: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    sensors: Sensors


ObservationKind = Literal["visual_observation", "sensor_indication"]
QualityStatus = Literal["Excellent", "Good", "Fair", "Poor", "Very Poor", "Insufficient Data"]


class Observation(BaseModel):
    item: str = Field(max_length=120)
    kind: ObservationKind
    evidence: str = Field(max_length=500)


Category = Literal["Solid waste", "Mud / sediment", "Oil / grease", "Soap / foam", "Algae / organic", "Discolouration", "Sewage-like", "Chemical-suspect"]
FindingState = Literal["Present", "Possible", "Absent"]
RiskLevel = Literal["Low", "Moderate", "High"]


class VisionFinding(BaseModel):
    category: Category
    state: FindingState
    severity: Literal[0, 1, 2, 3]
    confidence: int
    coverage_pct: int
    evidence: str = Field(max_length=300)


class Finding(VisionFinding):
    sensor_evidence: list[str] = Field(default_factory=list)


class Driver(BaseModel):
    title: str
    detail: str
    severity: Literal[0, 1, 2, 3]


class Inference(BaseModel):
    verdict: str
    seen: str
    sensors: str
    suggests: list[str]
    drivers: list[Driver]
    next_steps: list[str]


class VisionAnalysis(BaseModel):
    observations: list[Observation] = Field(max_length=30)
    summary: str = Field(max_length=1000)
    limitations: list[str] = Field(max_length=10)
    findings: list[VisionFinding] = Field(max_length=10)


Rating = Literal["Terrible", "Poor", "Fair", "Good", "Very good"]


class ImageValidation(BaseModel):
    shows_water: bool
    details: str


class ImageObservation(BaseModel):
    image: str
    visible_details: list[str]
    possible_interpretation: list[str]
    uncertainties: list[str]


class SensorAssessment(BaseModel):
    sensor: Literal["turbidity", "pH", "TDS"]
    value: str | None
    what_it_measures: str
    reading_interpretation: str | None
    assessment_effect: str | None
    limitations: list[str]


class AgentScores(BaseModel):
    image_score: int | None
    image_score_reasoning: str | None
    sensor_score: int | None
    sensor_score_reasoning: str | None
    final_score: int | None
    rating: Rating | None
    calculation: str | None


class ContaminationCheck(BaseModel):
    item: str
    source: Literal["image", "sensor"]
    present: bool | None
    evidence: str | None


class AgentReport(BaseModel):
    image_validation: ImageValidation
    image_observations: list[ImageObservation]
    sensor_assessments: list[SensorAssessment]
    scores: AgentScores
    sensor_inference: str | None = None
    contamination_checks: list[ContaminationCheck] = Field(default_factory=list)
    image_applicable: bool = True
    overall_inference: str | None
    limitations: list[str]


class WaterQualityAssessment(BaseModel):
    sample_id: str
    assessment_status: Literal["screening_only", "insufficient_data"]
    water_quality_index: int | None = Field(ge=0, le=100)
    water_quality_status: QualityStatus
    reasoning: list[str]
    observations: list[Observation]
    sensor_summary: Sensors | None
    limitations: list[str]
    rubric_version: str
    assessed_at: datetime
    findings: list[Finding] = Field(default_factory=list)
    risk_level: RiskLevel | None = None
    inference: Inference | None = None
    agent: AgentReport | None = None

    @field_validator("reasoning", "limitations")
    @classmethod
    def require_nonempty_items(cls, values: list[str]) -> list[str]:
        if any(not item.strip() for item in values):
            raise ValueError("Text items must not be empty")
        return values

    @model_validator(mode="after")
    def validate_score_and_status(self) -> "WaterQualityAssessment":
        if self.water_quality_index is None:
            if self.assessment_status != "insufficient_data" or self.water_quality_status != "Insufficient Data":
                raise ValueError("A missing score requires insufficient-data status")
        elif self.assessment_status != "screening_only" or self.water_quality_status != status_for_score(self.water_quality_index):
            raise ValueError("Status must match the configured WQI bands")
        return self


def rating_for(score: int) -> str:
    return "Terrible" if score < 20 else "Poor" if score < 40 else "Fair" if score < 60 else "Good" if score < 80 else "Very good"


def status_for_score(score: int) -> QualityStatus:
    if score >= 90:
        return "Excellent"
    if score >= 70:
        return "Good"
    if score >= 50:
        return "Fair"
    if score >= 25:
        return "Poor"
    return "Very Poor"
