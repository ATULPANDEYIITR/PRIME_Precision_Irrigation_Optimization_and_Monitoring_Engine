import copy
import unittest

from prime_engine.model import InputError
from prime_engine.forecast import calculate_seven_day_forecast


ZONE = {
    "zone_id": "north",
    "zone_name": "North field",
    "crop_name": "Wheat",
    "priority": 4,
    "area_ha": 1.0,
    "crop_coefficient": 1.0,
    "root_depth_m": 0.5,
    "available_water_mm_m": 120,
    "allowable_depletion_pct": 50,
    "current_depletion_pct": 40,
    "efficiency_pct": 85,
    "crop_stage": "mid_season",
}
WEATHER = [
    {"day_index": day, "eto_mm_day": 5.0, "effective_rain_mm": 0.0}
    for day in range(1, 8)
]
BASE = {"zones": [ZONE], "weather_days": WEATHER}


class SevenDayForecastTests(unittest.TestCase):
    def forecast(self, **overrides):
        payload = copy.deepcopy(BASE)
        payload.update(overrides)
        return calculate_seven_day_forecast(payload)

    def test_forecast_has_seven_daily_points_and_rollups(self):
        result = self.forecast()
        self.assertEqual(result["forecast_horizon_days"], 7)
        self.assertEqual(len(result["zones"][0]["daily"]), 7)
        self.assertEqual(len(result["daily_outlook"]), 7)

    def test_first_threshold_crossing_is_reported(self):
        result = self.forecast()
        zone = result["zones"][0]
        self.assertEqual(zone["trigger_day_index"], 2)
        self.assertEqual(zone["risk_status"], "trigger_expected")
        self.assertGreater(zone["recommended_gross_volume_m3"], 0)

    def test_already_triggered_zone_is_reported_as_now(self):
        zone = {**ZONE, "current_depletion_pct": 70}
        result = self.forecast(zones=[zone])
        self.assertEqual(result["zones"][0]["trigger_day_index"], 0)
        self.assertEqual(result["zones"][0]["trigger_day_label"], "Now")
        self.assertEqual(result["immediate_zone_count"], 1)

    def test_effective_rain_reduces_projected_depletion(self):
        dry = self.forecast()["zones"][0]["final_projected_depletion_mm"]
        wet_weather = [
            {**day, "effective_rain_mm": 10.0} for day in WEATHER
        ]
        wet = self.forecast(weather_days=wet_weather)["zones"][0]["final_projected_depletion_mm"]
        self.assertLess(wet, dry)

    def test_stage_transition_uses_next_coefficient_from_selected_day(self):
        zone = {
            **ZONE,
            "stage_change_day": 3,
            "next_crop_stage": "late_season",
            "next_crop_coefficient": 0.6,
        }
        result = self.forecast(zones=[zone])["zones"][0]
        self.assertEqual(result["daily"][1]["crop_coefficient_used"], 1.0)
        self.assertEqual(result["daily"][2]["crop_coefficient_used"], 0.6)
        self.assertEqual(result["daily"][2]["crop_stage"], "late_season")

    def test_zero_weather_demand_without_rain_keeps_initial_balance(self):
        still = [{**day, "eto_mm_day": 0.0} for day in WEATHER]
        result = self.forecast(weather_days=still)["zones"][0]
        self.assertAlmostEqual(result["final_projected_depletion_mm"], 24.0)

    def test_no_trigger_risk_is_reported(self):
        zone = {**ZONE, "current_depletion_pct": 0, "allowable_depletion_pct": 80}
        result = self.forecast(zones=[zone])
        self.assertEqual(result["zones"][0]["risk_status"], "below_trigger")
        self.assertEqual(result["trigger_within_horizon_zone_count"], 0)

    def test_weather_horizon_must_contain_seven_ordered_days(self):
        with self.assertRaises(InputError):
            self.forecast(weather_days=WEATHER[:6])
        wrong_order = copy.deepcopy(WEATHER)
        wrong_order[0]["day_index"] = 2
        with self.assertRaises(InputError):
            self.forecast(weather_days=wrong_order)

    def test_stage_transition_requires_a_valid_next_stage_profile(self):
        with self.assertRaises(InputError):
            self.forecast(zones=[{**ZONE, "stage_change_day": 3}])
        with self.assertRaises(InputError):
            self.forecast(zones=[{
                **ZONE, "stage_change_day": 3, "next_crop_stage": "unknown",
                "next_crop_coefficient": 3.0,
            }])

    def test_duplicate_zone_ids_and_unknown_fields_are_rejected(self):
        with self.assertRaises(InputError):
            self.forecast(zones=[ZONE, ZONE])
        with self.assertRaises(InputError):
            self.forecast(unexpected=True)

    def test_zone_count_is_bounded(self):
        zones = [{**ZONE, "zone_id": f"zone-{index}"} for index in range(31)]
        with self.assertRaises(InputError):
            self.forecast(zones=zones)


if __name__ == "__main__":
    unittest.main()
