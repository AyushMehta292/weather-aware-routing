from datetime import datetime, timezone
from django.test import SimpleTestCase

from .geo import haversine_miles, sample_route_checkpoints
from .risk import (
    classify_rain,
    classify_snow,
    classify_wind,
    evaluate_checkpoint_risk,
    rank_routes,
    summarize_route_risk,
)


class RiskRulesTests(SimpleTestCase):
    def test_wind_base_thresholds(self):
        self.assertEqual(classify_wind(24.9, 20000), ("low", False))
        self.assertEqual(classify_wind(25.0, 20000), ("moderate", False))
        self.assertEqual(classify_wind(34.9, 20000), ("moderate", False))
        self.assertEqual(classify_wind(35.0, 20000), ("high", False))
        self.assertEqual(classify_wind(44.9, 20000), ("high", False))
        self.assertEqual(classify_wind(45.0, 20000), ("severe", False))
        self.assertEqual(classify_wind(54.9, 20000), ("severe", False))
        self.assertEqual(classify_wind(55.0, 0), ("no_travel", False))

    def test_load_weight_escalation_rules(self):
        # 35-44 mph + >40,000 lb -> Severe
        self.assertEqual(classify_wind(38.0, 40000), ("high", False))
        self.assertEqual(classify_wind(38.0, 40001), ("severe", True))

        # 45-54 mph + >30,000 lb -> No Travel
        self.assertEqual(classify_wind(48.0, 30000), ("severe", False))
        self.assertEqual(classify_wind(48.0, 30001), ("no_travel", True))

        # >=55 mph -> No Travel regardless of load
        self.assertEqual(classify_wind(55.0, 5000), ("no_travel", False))
        self.assertEqual(classify_wind(62.0, 80000), ("no_travel", False))

    def test_rain_thresholds(self):
        self.assertEqual(classify_rain(0.09), "low")
        self.assertEqual(classify_rain(0.10), "moderate")
        self.assertEqual(classify_rain(0.25), "moderate")
        self.assertEqual(classify_rain(0.26), "high")
        self.assertEqual(classify_rain(0.50), "high")
        self.assertEqual(classify_rain(0.51), "severe")
        self.assertEqual(classify_rain(1.00), "severe")
        self.assertEqual(classify_rain(1.01), "no_travel")

    def test_snow_thresholds(self):
        self.assertEqual(classify_snow(0.49), "low")
        self.assertEqual(classify_snow(0.50), "moderate")
        self.assertEqual(classify_snow(1.00), "moderate")
        self.assertEqual(classify_snow(1.01), "high")
        self.assertEqual(classify_snow(2.00), "high")
        self.assertEqual(classify_snow(2.01), "severe")
        self.assertEqual(classify_snow(3.00), "severe")
        self.assertEqual(classify_snow(3.01), "no_travel")

    def test_checkpoint_takes_highest_hazard(self):
        res = evaluate_checkpoint_risk(
            wind_mph=36.0,
            rain_in_hr=0.05,
            snow_in_hr=2.5,
            load_weight_lb=35000,
        )
        self.assertEqual(res.level, "severe")
        self.assertEqual(res.wind_level, "high")
        self.assertEqual(res.snow_level, "severe")
        self.assertFalse(res.load_escalated)


class RouteRankingTests(SimpleTestCase):
    def _make_route(self, name, duration_sec, checkpoints):
        return {
            "id": name.lower().replace(" ", "-"),
            "name": name,
            "duration_seconds": duration_sec,
            "summary": summarize_route_risk(checkpoints),
        }

    def _cp(self, miles, level, score):
        return {
            "segment_miles": miles,
            "risk": {"level": level, "score": score, "load_escalated": False},
            "weather": {"wind_mph": 10, "rain_in_hr": 0, "snow_in_hr": 0},
        }

    def test_prefers_fewest_severe_over_faster_time(self):
        fast_severe = self._make_route(
            "Route 1",
            3600,
            [self._cp(50, "low", 0), self._cp(25, "severe", 3)],
        )
        slower_safe = self._make_route(
            "Route 2",
            4500,
            [self._cp(75, "moderate", 1)],
        )
        ranked = rank_routes([fast_severe, slower_safe])
        self.assertEqual(ranked[0]["name"], "Route 2")
        self.assertTrue(ranked[0]["is_recommended"])
        self.assertFalse(ranked[1]["is_recommended"])

    def test_tiebreaks_by_high_miles_then_avg_risk_then_duration(self):
        r_high = self._make_route("Route A", 3000, [self._cp(50, "high", 2)])
        r_mod_slow = self._make_route("Route B", 4200, [self._cp(50, "moderate", 1)])
        r_mod_fast = self._make_route("Route C", 3900, [self._cp(50, "moderate", 1)])

        ranked = rank_routes([r_high, r_mod_slow, r_mod_fast])
        self.assertEqual([r["name"] for r in ranked], ["Route C", "Route B", "Route A"])


class SamplingTests(SimpleTestCase):
    def test_checkpoint_intervals_and_etas(self):
        # Straight east-west line roughly ~100 miles along 40N
        coords = [[-90.0, 40.0], [-88.11, 40.0]]
        dist = haversine_miles(40.0, -90.0, 40.0, -88.11)
        dep = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

        cps = sample_route_checkpoints(
            coordinates=coords,
            total_distance_miles=dist,
            total_duration_seconds=7200,
            departure_dt=dep,
            interval_miles=25,
        )
        self.assertGreaterEqual(len(cps), 5)
        self.assertEqual(cps[0]["mile_marker"], 0.0)
        self.assertEqual(cps[1]["mile_marker"], 25.0)
        self.assertAlmostEqual(sum(cp["segment_miles"] for cp in cps), dist, delta=0.5)
        self.assertEqual(cps[-1]["hours_from_departure"], 2.0)
