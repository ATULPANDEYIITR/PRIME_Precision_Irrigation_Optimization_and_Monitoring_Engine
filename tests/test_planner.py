import copy
import unittest

from prime_engine.model import InputError
from prime_engine.planner import calculate_multi_zone_plan


ZONE_A = {
    "zone_id": "north",
    "zone_name": "North field",
    "crop_name": "Wheat",
    "priority": 3,
    "area_ha": 1.0,
    "eto_mm_day": 5.0,
    "crop_coefficient": 1.1,
    "root_depth_m": 0.5,
    "available_water_mm_m": 120,
    "allowable_depletion_pct": 50,
    "current_depletion_pct": 60,
    "efficiency_pct": 85,
    "effective_rain_mm": 0,
}
ZONE_B = {
    **ZONE_A,
    "zone_id": "south",
    "zone_name": "South field",
    "priority": 5,
    "area_ha": 0.5,
    "current_depletion_pct": 70,
    "efficiency_pct": 90,
}
BASE_PLAN = {
    "zones": [ZONE_A, ZONE_B],
    "water_budget_m3": 2000,
    "pump_capacity_m3_per_hour": 100,
    "operating_start_hour": 6,
    "operating_hours": 12,
}


class MultiZonePlannerTests(unittest.TestCase):
    def plan(self, **overrides):
        payload = copy.deepcopy(BASE_PLAN)
        payload.update(overrides)
        return calculate_multi_zone_plan(payload)

    def test_full_plan_schedules_all_triggered_zones(self):
        result = self.plan()
        self.assertEqual(result["plan_status"], "fully_scheduled")
        self.assertEqual(result["triggered_zone_count"], 2)
        self.assertEqual(result["scheduled_zone_count"], 2)
        self.assertAlmostEqual(
            result["scheduled_volume_m3"], result["requested_volume_m3"], places=2
        )

    def test_priority_orders_equal_urgency_zones(self):
        result = self.plan()
        self.assertEqual(result["schedule"][0]["zone_id"], "south")
        self.assertEqual(result["schedule"][0]["sequence"], 1)

    def test_water_budget_caps_allocation_without_overrun(self):
        result = self.plan(water_budget_m3=400)
        self.assertEqual(result["plan_status"], "constrained")
        self.assertAlmostEqual(result["scheduled_volume_m3"], 400.0, places=2)
        self.assertLessEqual(result["scheduled_volume_m3"], result["water_budget_m3"])
        self.assertGreater(result["unallocated_volume_m3"], 0)

    def test_pump_window_caps_allocation(self):
        result = self.plan(water_budget_m3=5000, pump_capacity_m3_per_hour=50, operating_hours=2)
        self.assertEqual(result["plan_status"], "constrained")
        self.assertLessEqual(result["scheduled_volume_m3"], 100.0 + 1e-7)

    def test_monitoring_zones_are_not_scheduled(self):
        quiet_zone = {**ZONE_A, "zone_id": "quiet", "current_depletion_pct": 10}
        result = self.plan(zones=[quiet_zone])
        self.assertEqual(result["plan_status"], "no_irrigation_required")
        self.assertEqual(result["scheduled_zone_count"], 0)
        self.assertEqual(result["zones"][0]["plan_status"], "monitor")

    def test_partial_allocation_reports_depth_and_remaining_volume(self):
        result = self.plan(water_budget_m3=100)
        first = result["schedule"][0]
        zone = next(row for row in result["zones"] if row["zone_id"] == first["zone_id"])
        self.assertEqual(first["status"], "partially_scheduled")
        self.assertGreater(zone["allocated_gross_depth_mm"], 0)
        self.assertGreater(zone["unallocated_volume_m3"], 0)
        self.assertLess(zone["estimated_net_depth_mm"], zone["allocated_gross_depth_mm"])

    def test_schedule_window_stays_inside_requested_hours(self):
        result = self.plan(operating_start_hour=7, operating_hours=4, pump_capacity_m3_per_hour=100)
        for task in result["schedule"]:
            self.assertLessEqual(task["duration_hours"], 4)
            self.assertGreaterEqual(task["start_time"], "07:00")
            self.assertLessEqual(task["end_time"], "11:00")

    def test_duplicate_ids_are_rejected(self):
        duplicate = {**ZONE_B, "zone_id": ZONE_A["zone_id"]}
        with self.assertRaises(InputError):
            self.plan(zones=[ZONE_A, duplicate])

    def test_invalid_zone_priority_is_rejected(self):
        invalid = {**ZONE_A, "priority": 6}
        with self.assertRaises(InputError):
            self.plan(zones=[invalid])

    def test_zone_count_is_bounded(self):
        zones = [{**ZONE_A, "zone_id": f"zone-{index}"} for index in range(31)]
        with self.assertRaises(InputError):
            self.plan(zones=zones)

    def test_operating_window_cannot_cross_midnight(self):
        with self.assertRaises(InputError):
            self.plan(operating_start_hour=20, operating_hours=8)

    def test_unknown_and_missing_plan_fields_are_rejected(self):
        with self.assertRaises(InputError):
            self.plan(unexpected=True)
        invalid = dict(BASE_PLAN)
        del invalid["water_budget_m3"]
        with self.assertRaises(InputError):
            calculate_multi_zone_plan(invalid)

    def test_zero_water_budget_defers_triggered_zones(self):
        result = self.plan(water_budget_m3=0)
        self.assertEqual(result["scheduled_zone_count"], 0)
        self.assertEqual(result["plan_status"], "constrained")
        self.assertAlmostEqual(result["unallocated_volume_m3"], result["requested_volume_m3"])


if __name__ == "__main__":
    unittest.main()
