import unittest
from datetime import date, datetime, timedelta, timezone
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
import json

from prime_engine.analytics import build_run_analytics
from prime_engine.server import create_server
from prime_engine.store import RunStore


class RunAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 29)

    def record(self, offset_days, run_type, status, volume, record_id):
        created = datetime.combine(
            self.today - timedelta(days=offset_days),
            datetime.min.time(),
            tzinfo=timezone.utc,
        ).isoformat().replace("+00:00", "Z")
        return {
            "id": record_id,
            "run_type": run_type,
            "status": status,
            "volume_m3": volume,
            "created_at": created,
        }

    def test_aggregates_daily_activity_by_run_type_and_status(self):
        records = [
            self.record(0, "recommendation", "irrigate_now", 18.5, "a"),
            self.record(0, "plan", "fully_scheduled", 32, "b"),
            self.record(1, "forecast", "trigger_expected", 11, "c"),
            self.record(2, "recommendation", "monitor", 0, "d"),
        ]
        result = build_run_analytics(records, days=7, today=self.today)

        self.assertEqual(result["records_in_window"], 4)
        self.assertEqual(result["records_by_type"]["recommendation"]["count"], 2)
        self.assertEqual(result["records_by_type"]["plan"]["estimated_volume_m3"], 32)
        self.assertEqual(result["records_by_type"]["forecast"]["count"], 1)
        self.assertEqual(result["daily_activity"][-1]["total"], 2)
        self.assertEqual(result["daily_activity"][-2]["forecast"], 1)
        self.assertEqual(result["latest_run"]["id"], "b")
        self.assertEqual(
            {item["status"] for item in result["status_counts"]},
            {"irrigate_now", "fully_scheduled", "trigger_expected", "monitor"},
        )

    def test_excludes_records_outside_window_and_unknown_run_types(self):
        records = [
            self.record(8, "recommendation", "irrigate_now", 4, "old"),
            self.record(0, "unexpected", "unknown", 3, "other"),
        ]
        result = build_run_analytics(records, days=7, today=self.today)
        self.assertEqual(result["records_in_window"], 0)
        self.assertIsNone(result["latest_run"])
        self.assertEqual(sum(day["total"] for day in result["daily_activity"]), 0)

    def test_rejects_unsupported_windows(self):
        for days in (0, 5, 31, True):
            with self.subTest(days=days), self.assertRaises(ValueError):
                build_run_analytics([], days=days, today=self.today)

    def test_handles_invalid_dates_and_non_finite_volumes(self):
        records = [
            {"id": "bad", "run_type": "plan", "created_at": "not-a-date", "volume_m3": 99},
            self.record(0, "plan", "ready", float("nan"), "nan"),
            self.record(0, "plan", "ready", -1, "negative"),
        ]
        result = build_run_analytics(records, days=14, today=self.today)
        self.assertEqual(result["records_in_window"], 2)
        self.assertEqual(result["records_by_type"]["plan"]["estimated_volume_m3"], 0)

    def test_clearly_reports_the_100_record_sample_limit(self):
        records = [self.record(0, "forecast", "watch", 1, str(index)) for index in range(100)]
        result = build_run_analytics(records, today=self.today)
        self.assertEqual(result["sampled_records"], 100)
        self.assertTrue(result["sample_limit_reached"])


class AnalyticsEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = RunStore(":memory:")
        cls.store.save_run("recommendation", {"field": "A"}, {"status": "irrigate_now", "gross_volume_m3": 10})
        cls.store.save_run("plan", {"field": "B"}, {"plan_status": "fully_scheduled", "scheduled_volume_m3": 20})
        cls.server = create_server("127.0.0.1", 0, run_store=cls.store)
        cls.thread = Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.store.close()

    def test_analytics_endpoint_returns_real_persisted_counts(self):
        with urlopen(self.base_url + "/api/analytics?days=7", timeout=3) as response:
            data = json.loads(response.read())
        self.assertEqual(data["source"], "persisted_run_history")
        self.assertEqual(data["records_in_window"], 2)
        self.assertEqual(data["records_by_type"]["recommendation"]["count"], 1)
        self.assertEqual(data["records_by_type"]["plan"]["count"], 1)
        self.assertEqual(len(data["daily_activity"]), 7)

    def test_analytics_endpoint_rejects_bad_or_duplicate_windows(self):
        for path in ("/api/analytics?days=5", "/api/analytics?days=x", "/api/analytics?days=7&days=14"):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                urlopen(self.base_url + path, timeout=3)
            self.assertEqual(error.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
