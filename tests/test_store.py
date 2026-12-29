import json
import os
import stat
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from prime_engine.server import create_server
from prime_engine.store import RunStore, StoreError

REQUEST = {"area_ha": 1.0, "crop": "Wheat"}
RESULT = {"status": "irrigate_now", "gross_volume_m3": 12.5}


class RunStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "prime.sqlite3"
        self.store = RunStore(self.database_path)

    def tearDown(self):
        self.store.close()
        self.temp_dir.cleanup()

    def test_migration_round_trip_and_restart_durability(self):
        saved = self.store.save_run("recommendation", REQUEST, RESULT)
        self.assertTrue(saved["created_at"].endswith("Z"))
        detail = self.store.get_run(saved["id"])
        self.assertEqual(detail["request"], REQUEST)
        self.assertEqual(detail["result"], RESULT)
        self.assertTrue(self.store.ping())
        self.store.close()
        self.store = RunStore(self.database_path)
        self.assertEqual(self.store.get_run(saved["id"])["result"], RESULT)

    def test_schema_version_is_recorded(self):
        with sqlite3.connect(self.database_path) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 1)

    def test_database_file_is_owner_only_on_posix(self):
        if os.name != "posix":
            self.skipTest("POSIX file permission semantics are not available.")
        self.assertEqual(stat.S_IMODE(self.database_path.stat().st_mode), 0o600)

    def test_filters_and_limits(self):
        self.store.save_run("recommendation", REQUEST, RESULT)
        plan = self.store.save_run("plan", {"zones": []}, {"plan_status": "constrained", "scheduled_volume_m3": 4})
        self.store.save_run("forecast", {"zones": []}, {"forecast_status": "watch", "recommended_gross_volume_m3": 3})
        self.assertEqual(len(self.store.list_runs(limit=2)), 2)
        self.assertEqual(self.store.list_runs("plan")[0]["id"], plan["id"])
        self.assertEqual(self.store.list_runs("recommendation")[0]["volume_m3"], 12.5)

    def test_invalid_values_are_rejected(self):
        for action in (
            lambda: self.store.save_run("sensor", REQUEST, RESULT),
            lambda: self.store.list_runs("other"),
            lambda: self.store.list_runs(limit=101),
            lambda: self.store.save_run("plan", REQUEST, {"value": float("nan")}),
        ):
            with self.assertRaises(ValueError):
                action()

    def test_newer_database_schema_is_not_downgraded(self):
        self.store.close()
        with sqlite3.connect(self.database_path) as connection:
            connection.execute("PRAGMA user_version = 99")
        with self.assertRaises(StoreError):
            RunStore(self.database_path)

    def test_concurrent_writes_are_serialized(self):
        errors = []
        lock = threading.Lock()
        def writer():
            try:
                for _ in range(10):
                    self.store.save_run("recommendation", REQUEST, RESULT)
            except Exception as exc:
                with lock:
                    errors.append(exc)
        threads = [threading.Thread(target=writer) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(len(self.store.list_runs(limit=100)), 60)


VALID_INPUT = {
    "area_ha": 1, "eto_mm_day": 5, "crop_coefficient": 1.1,
    "root_depth_m": 0.5, "available_water_mm_m": 120,
    "allowable_depletion_pct": 50, "current_depletion_pct": 60,
    "efficiency_pct": 85, "effective_rain_mm": 0,
}


class HistoryEndpointTests(unittest.TestCase):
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

    def test_calculation_is_persisted_and_history_api_returns_it(self):
        request = Request(
            self.base_url + "/api/recommendation",
            data=json.dumps(VALID_INPUT).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            result = json.loads(response.read())
        record_id = result["record_id"]
        self.assertEqual(len(record_id), 32)
        self.assertIn("recorded_at", result)
        with urlopen(self.base_url + "/api/history?run_type=recommendation&limit=5", timeout=3) as response:
            history = json.loads(response.read())
        self.assertEqual(history["runs"][0]["id"], record_id)
        with urlopen(self.base_url + "/api/history/" + record_id, timeout=3) as response:
            detail = json.loads(response.read())
        self.assertEqual(detail["request"]["current_depletion_pct"], 60)
        self.assertIn("gross_volume_m3", detail["result"])

    def test_history_validation_and_not_found(self):
        for path, expected in (
            ("/api/history?limit=1000", 400),
            ("/api/history?run_type=invalid", 400),
            ("/api/history?limit=3&limit=4", 400),
            ("/api/history/" + "0" * 32, 404),
        ):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                urlopen(self.base_url + path, timeout=3)
            self.assertEqual(error.exception.code, expected)


if __name__ == "__main__":
    unittest.main()
