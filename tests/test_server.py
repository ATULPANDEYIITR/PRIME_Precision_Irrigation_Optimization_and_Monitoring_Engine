import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from prime_engine.server import create_server

VALID = {
    "area_ha": 1, "eto_mm_day": 5, "crop_coefficient": 1.1,
    "root_depth_m": 0.5, "available_water_mm_m": 120,
    "allowable_depletion_pct": 50, "current_depletion_pct": 60,
    "efficiency_pct": 85, "effective_rain_mm": 0,
}


class ServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_health_endpoint_and_security_headers(self):
        with urlopen(self.base_url + "/api/health", timeout=3) as response:
            data = json.loads(response.read())
            self.assertEqual(data["status"], "ok")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_dashboard_is_served(self):
        with urlopen(self.base_url + "/", timeout=3) as response:
            self.assertIn(b"Make every", response.read())

    def test_recommendation_endpoint(self):
        request = Request(
            self.base_url + "/api/recommendation", data=json.dumps(VALID).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=3) as response:
            data = json.loads(response.read())
            self.assertIn(data["status"], {"irrigate_now", "monitor"})
            self.assertIn("gross_volume_m3", data)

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
            self.base_url + "/api/recommendation", data=b" " * 17000,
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
