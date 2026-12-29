import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from prime_engine.server import create_server
from prime_engine.store import RunStore

VALID = {
    "area_ha": 1, "eto_mm_day": 5, "crop_coefficient": 1.1,
    "root_depth_m": 0.5, "available_water_mm_m": 120,
    "allowable_depletion_pct": 50, "current_depletion_pct": 60,
    "efficiency_pct": 85, "effective_rain_mm": 0,
}
FORECAST = {
    "zones": [{
        "zone_id": "north", "zone_name": "North field", "crop_name": "Wheat",
        "priority": 4, "area_ha": 1, "crop_coefficient": 1.1, "root_depth_m": 0.5,
        "available_water_mm_m": 120, "allowable_depletion_pct": 50,
        "current_depletion_pct": 40, "efficiency_pct": 85, "crop_stage": "mid_season",
    }],
    "weather_days": [
        {"day_index": day, "eto_mm_day": 5, "effective_rain_mm": 0}
        for day in range(1, 8)
    ],
}
PLAN = {
    "zones": [{
        "zone_id": "north", "zone_name": "North field", "priority": 4, **VALID
    }],
    "water_budget_m3": 1000,
    "pump_capacity_m3_per_hour": 50,
    "operating_start_hour": 6,
    "operating_hours": 8,
}


class ServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = RunStore(":memory:")
        cls.server = create_server("127.0.0.1", 0, run_store=cls.store)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.store.close()

    def test_health_endpoint_and_security_headers(self):
        with urlopen(self.base_url + "/api/health", timeout=3) as response:
            data = json.loads(response.read())
            self.assertEqual(data["status"], "ok")
            self.assertEqual(data["database"], "ok")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_dashboard_is_served(self):
        with urlopen(self.base_url + "/", timeout=3) as response:
            self.assertIn(b"Make every", response.read())

    def test_history_dashboard_script_is_served(self):
        with urlopen(self.base_url + "/history.js", timeout=3) as response:
            self.assertEqual(response.headers["Content-Type"], "text/javascript; charset=utf-8")
            self.assertIn(b"prime:run-saved", response.read())

    def test_analytics_dashboard_script_is_served(self):
        with urlopen(self.base_url + "/analytics.js", timeout=3) as response:
            self.assertEqual(response.headers["Content-Type"], "text/javascript; charset=utf-8")
            self.assertIn(b"/api/analytics", response.read())

    def test_workspace_ui_script_is_served(self):
        with urlopen(self.base_url + "/ui.js", timeout=3) as response:
            self.assertEqual(response.headers["Content-Type"], "text/javascript; charset=utf-8")
            self.assertIn(b"accent-toggle", response.read())

    def test_recommendation_endpoint(self):
        request = Request(
            self.base_url + "/api/recommendation", data=json.dumps(VALID).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=3) as response:
            data = json.loads(response.read())
            self.assertIn(data["status"], {"irrigate_now", "monitor"})
            self.assertIn("gross_volume_m3", data)

    def test_multi_zone_planning_endpoint(self):
        request = Request(
            self.base_url + "/api/plan", data=json.dumps(PLAN).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=3) as response:
            data = json.loads(response.read())
            self.assertEqual(data["zone_count"], 1)
            self.assertIn(data["plan_status"], {"fully_scheduled", "constrained"})
            self.assertIn("schedule", data)

    def test_seven_day_forecast_endpoint(self):
        request = Request(
            self.base_url + "/api/forecast", data=json.dumps(FORECAST).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=3) as response:
            data = json.loads(response.read())
            self.assertEqual(data["forecast_horizon_days"], 7)
            self.assertEqual(len(data["daily_outlook"]), 7)
            self.assertIn("zones", data)

    def test_invalid_forecast_returns_400(self):
        request = Request(
            self.base_url + "/api/forecast", data=json.dumps({"zones": []}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)
        self.assertEqual(error.exception.code, 400)

    def test_invalid_multi_zone_plan_returns_400(self):
        request = Request(
            self.base_url + "/api/plan", data=json.dumps({"zones": []}).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)
        self.assertEqual(error.exception.code, 400)

    def test_invalid_json_returns_400(self):
        request = Request(
            self.base_url + "/api/recommendation", data=b"{invalid",
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)
        self.assertEqual(error.exception.code, 400)

    def test_wrong_content_type_returns_415(self):
        request = Request(
            self.base_url + "/api/recommendation", data=b"{}",
            headers={"Content-Type": "text/plain"}, method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)
        self.assertEqual(error.exception.code, 415)

    def test_oversized_payload_returns_413(self):
        request = Request(
            self.base_url + "/api/recommendation", data=b" " * 70000,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)
        self.assertEqual(error.exception.code, 413)

    def test_unknown_route_returns_404(self):
        with self.assertRaises(HTTPError) as error:
            urlopen(self.base_url + "/not-a-route", timeout=3)
        self.assertEqual(error.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
