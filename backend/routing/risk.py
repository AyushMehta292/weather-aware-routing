from dataclasses import dataclass
from typing import Any

RISK_LEVELS = ("low", "moderate", "high", "severe", "no_travel")

RISK_LABELS = {
    "low": "Low",
    "moderate": "Moderate",
    "high": "High",
    "severe": "Severe",
    "no_travel": "No Travel",
}

RISK_SCORES = {
    "low": 0,
    "moderate": 1,
    "high": 2,
    "severe": 3,
    "no_travel": 4,
}


@dataclass(frozen=True)
class CheckpointRisk:
    level: str
    score: int
    wind_level: str
    rain_level: str
    snow_level: str
    load_escalated: bool
    reasons: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "level": self.level,
            "label": RISK_LABELS[self.level],
            "score": self.score,
            "wind_level": self.wind_level,
            "rain_level": self.rain_level,
            "snow_level": self.snow_level,
            "load_escalated": self.load_escalated,
            "reasons": self.reasons,
        }


def classify_wind(wind_mph: float, load_weight_lb: float) -> tuple[str, bool]:
    """
    Classify wind speed (mph) with load-weight escalation rules:
      >= 55 mph                  -> no_travel (any load)
      45-54 mph + > 30,000 lb    -> no_travel (escalated from severe)
      35-44 mph + > 40,000 lb    -> severe (escalated from high)
    """
    if wind_mph >= 55.0:
        return "no_travel", False
    if wind_mph >= 45.0:
        if load_weight_lb > 30000:
            return "no_travel", True
        return "severe", False
    if wind_mph >= 35.0:
        if load_weight_lb > 40000:
            return "severe", True
        return "high", False
    if wind_mph >= 25.0:
        return "moderate", False
    return "low", False


def classify_rain(rain_in_hr: float) -> str:
    if rain_in_hr > 1.00:
        return "no_travel"
    if rain_in_hr > 0.50:
        return "severe"
    if rain_in_hr > 0.25:
        return "high"
    if rain_in_hr >= 0.10:
        return "moderate"
    return "low"


def classify_snow(snow_in_hr: float) -> str:
    if snow_in_hr > 3.0:
        return "no_travel"
    if snow_in_hr > 2.0:
        return "severe"
    if snow_in_hr > 1.0:
        return "high"
    if snow_in_hr >= 0.5:
        return "moderate"
    return "low"


def evaluate_checkpoint_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_weight_lb: float,
) -> CheckpointRisk:
    wind_level, load_escalated = classify_wind(wind_mph, load_weight_lb)
    rain_level = classify_rain(rain_in_hr)
    snow_level = classify_snow(snow_in_hr)

    best_score = max(
        RISK_SCORES[wind_level],
        RISK_SCORES[rain_level],
        RISK_SCORES[snow_level],
    )
    overall = RISK_LEVELS[best_score]

    reasons: list[str] = []
    if RISK_SCORES[wind_level] == best_score and best_score > 0:
        if load_escalated:
            reasons.append(
                f"Wind {wind_mph:.0f} mph escalated to {RISK_LABELS[wind_level]} for {int(load_weight_lb):,} lb load"
            )
        else:
            reasons.append(f"Wind {wind_mph:.0f} mph ({RISK_LABELS[wind_level]})")
    if RISK_SCORES[rain_level] == best_score and best_score > 0:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr ({RISK_LABELS[rain_level]})")
    if RISK_SCORES[snow_level] == best_score and best_score > 0:
        reasons.append(f"Snow {snow_in_hr:.2f} in/hr ({RISK_LABELS[snow_level]})")

    if not reasons:
        reasons.append("Clear conditions")

    return CheckpointRisk(
        level=overall,
        score=best_score,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        load_escalated=load_escalated and RISK_SCORES[wind_level] == best_score,
        reasons=reasons,
    )
