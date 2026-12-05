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


def summarize_route_risk(checkpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate distance-weighted risk exposure across a route's checkpoints."""
    miles_by_level = {level: 0.0 for level in RISK_LEVELS}
    total_miles = 0.0
    weighted_score_sum = 0.0
    max_score = 0
    max_wind = 0.0
    max_rain = 0.0
    max_snow = 0.0
    load_escalated_count = 0

    for cp in checkpoints:
        seg = float(cp.get("segment_miles", 0.0))
        risk = cp["risk"]
        weather = cp["weather"]
        level = risk["level"]
        score = int(risk["score"])

        miles_by_level[level] += seg
        total_miles += seg
        weighted_score_sum += score * seg
        if score > max_score:
            max_score = score
        if risk.get("load_escalated"):
            load_escalated_count += 1

        max_wind = max(max_wind, float(weather.get("wind_mph", 0.0)))
        max_rain = max(max_rain, float(weather.get("rain_in_hr", 0.0)))
        max_snow = max(max_snow, float(weather.get("snow_in_hr", 0.0)))

    avg_risk = (weighted_score_sum / total_miles) if total_miles > 0 else 0.0
    overall_level = RISK_LEVELS[max_score]

    return {
        "overall_level": overall_level,
        "overall_label": RISK_LABELS[overall_level],
        "max_score": max_score,
        "avg_risk": round(avg_risk, 3),
        "miles_by_level": {k: round(v, 1) for k, v in miles_by_level.items()},
        "no_travel_miles": round(miles_by_level["no_travel"], 1),
        "severe_miles": round(miles_by_level["severe"], 1),
        "high_miles": round(miles_by_level["high"], 1),
        "moderate_miles": round(miles_by_level["moderate"], 1),
        "low_miles": round(miles_by_level["low"], 1),
        "peak_wind_mph": round(max_wind, 1),
        "peak_rain_in_hr": round(max_rain, 2),
        "peak_snow_in_hr": round(max_snow, 2),
        "load_escalated_checkpoints": load_escalated_count,
    }


def _route_sort_key(route: dict[str, Any]) -> tuple[float, float, float, float, float]:
    s = route["summary"]
    # Priority: fewest No Travel miles -> fewest Severe miles -> fewest High miles ->
    # lowest average risk -> shortest travel time.
    return (
        float(s["no_travel_miles"]),
        float(s["severe_miles"]),
        float(s["high_miles"]),
        float(s["avg_risk"]),
        float(route["duration_seconds"]),
    )


def _format_minutes_diff(seconds_diff: float) -> str:
    mins = max(1, round(abs(seconds_diff) / 60.0))
    if mins < 60:
        return f"{mins} min"
    hrs, rem = divmod(mins, 60)
    return f"{hrs}h {rem}m" if rem else f"{hrs}h"


def rank_routes(routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort candidate routes from safest/best to worst and attach recommendation metadata."""
    if not routes:
        return []

    ranked = sorted(routes, key=_route_sort_key)

    for idx, route in enumerate(ranked):
        route["rank"] = idx + 1
        route["is_recommended"] = idx == 0

    best = ranked[0]
    best_s = best["summary"]

    if best_s["no_travel_miles"] > 0:
        best["recommendation_reason"] = (
            f"All routes hit No Travel conditions; this option minimizes exposure "
            f"({best_s['no_travel_miles']:.0f} mi No Travel). Delaying departure is advised."
        )
    elif len(ranked) == 1:
        best["recommendation_reason"] = "Only viable route found for this origin and destination."
    else:
        runner_up = ranked[1]
        ru_s = runner_up["summary"]
        if ru_s["no_travel_miles"] > best_s["no_travel_miles"]:
            best["recommendation_reason"] = (
                f"Avoids {ru_s['no_travel_miles']:.0f} mi of No Travel conditions present on {runner_up['name']}."
            )
        elif ru_s["severe_miles"] > best_s["severe_miles"]:
            best["recommendation_reason"] = (
                f"Fewest severe-weather miles ({best_s['severe_miles']:.0f} mi vs {ru_s['severe_miles']:.0f} mi on {runner_up['name']})."
            )
        elif ru_s["high_miles"] > best_s["high_miles"]:
            best["recommendation_reason"] = (
                f"Fewest high-risk miles ({best_s['high_miles']:.0f} mi vs {ru_s['high_miles']:.0f} mi on {runner_up['name']})."
            )
        elif ru_s["avg_risk"] - best_s["avg_risk"] >= 0.05:
            best["recommendation_reason"] = (
                f"Lowest average corridor risk ({best_s['avg_risk']:.2f} vs {ru_s['avg_risk']:.2f} on {runner_up['name']})."
            )
        else:
            diff_sec = runner_up["duration_seconds"] - best["duration_seconds"]
            if diff_sec >= 60:
                best["recommendation_reason"] = (
                    f"Comparable weather risk across options; saves {_format_minutes_diff(diff_sec)} over {runner_up['name']}."
                )
            else:
                best["recommendation_reason"] = (
                    "Best overall balance of low weather exposure and shortest drive time."
                )

    for route in ranked[1:]:
        route["recommendation_reason"] = ""

    return ranked

