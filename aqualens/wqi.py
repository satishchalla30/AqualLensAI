"""Provisional, deterministic screening rubric. Not a regulatory WQI."""

from dataclasses import dataclass

from .schemas import Sensors, status_for_score

RUBRIC_VERSION = "provisional-v1"


@dataclass(frozen=True)
class ScoreResult:
    index: int | None
    status: str
    component_scores: dict[str, int]
    explanation: list[str]


def _turbidity_score(value: float) -> int:
    if value <= 1:
        return 100
    if value <= 5:
        return 90
    if value <= 10:
        return 75
    if value <= 50:
        return 45
    return 10


def _ph_score(value: float) -> int:
    if 6.5 <= value <= 8.5:
        return 100
    if 6.0 <= value < 6.5 or 8.5 < value <= 9.0:
        return 80
    if 5.0 <= value < 6.0 or 9.0 < value <= 10.0:
        return 50
    return 10


def _tds_score(value: float) -> int:
    if value <= 300:
        return 100
    if value <= 600:
        return 80
    if value <= 1000:
        return 55
    if value <= 2000:
        return 30
    return 10


def calculate_wqi(sensors: Sensors) -> ScoreResult:
    if not sensors.complete:
        missing = [n for n, v in (("turbidity", sensors.turbidity_ntu), ("pH", sensors.ph), ("TDS", sensors.tds_mg_l)) if v is None]
        return ScoreResult(None, "Insufficient Data", {}, [f"The sensor index is Not Known because {', '.join(missing)} {'was' if len(missing) == 1 else 'were'} not provided; the assessment relies on the image only."])
    components = {
        "turbidity": _turbidity_score(sensors.turbidity_ntu),
        "pH": _ph_score(sensors.ph),
        "TDS": _tds_score(sensors.tds_mg_l),
    }
    # Equal weighting is a transparent placeholder pending domain review.
    score = round(sum(components.values()) / len(components))
    explanation = [
        f"Provisional sensor rubric v{RUBRIC_VERSION} component scores: turbidity {components['turbidity']}/100, pH {components['pH']}/100, TDS {components['TDS']}/100.",
        "The overall index is the equally weighted mean of the three component scores; it is not a validated or regulatory WQI.",
    ]
    return ScoreResult(score, status_for_score(score), components, explanation)
