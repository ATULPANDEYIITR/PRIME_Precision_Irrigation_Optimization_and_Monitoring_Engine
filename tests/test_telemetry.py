import json
import re
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http.server import BaseHTTPRequestHandler
from prime_engine.server import PrimeRequestHandler, create_server
from prime_engine.store import RunStore
from prime_engine.telemetry import RequestMetrics


class RequestMetricsTests(unittest.TestCase):
    def test_prometheus_counters_and_histograms_use_bounded_labels(self):
        metrics = RequestMetrics()
        metrics.record("get", "/api/health?operator=private", 200, 0.003)
        metrics.record("POST", "/api/plan", 400, 0.12)
        metrics.record("DELETE", "/private/field/zone-17?token=secret", 404, 2.0)

        rendered = metrics.render_prometheus()
        self.assertIn("# TYPE prime_http_requests_total counter", rendered)
        self.assertIn("# TYPE prime_http_request_duration_seconds histogram", rendered)
        self.assertIn('method="GET",route="/api/health",status="200"', rendered)
        self.assertIn('method="POST",route="/api/plan",status="400"', rendered)
        self.assertIn('method="DELETE",route="/unmatched",status="404"', rendered)
        self.assertIn('le="+Inf"', rendered)
        self.assertNotIn("operator=private", rendered)
        self.assertNotIn("token=secret", rendered)
        self.assertNotIn("zone-17", rendered)

    def test_invalid_duration_is_safely_normalized(self):
        metrics = RequestMetrics()
        metrics.record("GET", "/api/health", 200, float("nan"))
        metrics.record("GET", "/api/health", 200, -1)

        rendered = metrics.render_prometheus()
        self.assertIn('le="0.005"} 2', rendered)
        self.assertIn('prime_http_request_duration_seconds_sum{method="GET",route="/api/health"} 0.000000', rendered)

    def test_concurrent_updates_are_not_lost(self):
        metrics = RequestMetrics()
        thread_count = 8
        events_per_thread = 100

        def record_events():
            for _ in range(events_per_thread):
                metrics.record("POST", "/api/forecast", 200, 0.04)

        workers = [
            threading.Thread(target=record_events)
            for _ in range(thread_count)
        ]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(timeout=3)
            self.assertFalse(worker.is_alive())

        rendered = metrics.render_prometheus()
        expected = thread_count * events_per_thread
        self.assertIn(
            f'prime_http_requests_total{{method="POST",route="/api/forecast",status="200"}} {expected}',
            rendered,
        )
        self.assertIn(
            f'prime_http_request_duration_seconds_count{{method="POST",route="/api/forecast"}} {expected}',
            rendered,
        )


class MetricsEndpointIntegrationTests(unittest.TestCase):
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

    def test_metrics_endpoint_returns_prometheus_text_and_security_headers(self):
        with urlopen(self.base_url + "/api/health?field_name=restricted", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertRegex(response.headers["X-Request-ID"], r"^[0-9a-f]{32}$")

        with urlopen(self.base_url + "/api/metrics", timeout=3) as response:
            rendered = response.read().decode("utf-8")
            self.assertIn("text/plain", response.headers["Content-Type"])
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")

        self.assertIn("# HELP prime_http_requests_total", rendered)
        self.assertIn("# TYPE prime_http_request_duration_seconds histogram", rendered)
        self.assertIn('route="/api/health"', rendered)
        self.assertNotIn("restricted", rendered)

    def test_valid_request_id_is_echoed(self):
        request = Request(
            self.base_url + "/api/health",
            headers={"X-Request-ID": "trace-2026.12_29"},
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.headers["X-Request-ID"], "trace-2026.12_29")

    def test_invalid_request_id_is_replaced_and_returned_for_api_errors(self):
        request = Request(
            self.base_url + "/api/recommendation",
            data=b"{}",
            headers={"Content-Type": "application/json", "X-Request-ID": "invalid trace id"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as error:
            urlopen(request, timeout=3)

        response_id = error.exception.headers["X-Request-ID"]
        payload = json.loads(error.exception.read())
        self.assertRegex(response_id, r"^[0-9a-f]{32}$")
        self.assertEqual(payload["request_id"], response_id)
        self.assertNotEqual(response_id, "invalid trace id")


class RequestLoggingTests(unittest.TestCase):
    def test_access_log_redacts_query_strings_and_unknown_paths(self):
        handler = object.__new__(PrimeRequestHandler)
        handler._prime_request_id = "trace-abc-123"
        handler.command = "GET"
        handler.path = "/private/customer?access_token=do-not-log"
        handler._prime_metrics_status = 200

        with patch.object(BaseHTTPRequestHandler, "log_message") as write_log:
            PrimeRequestHandler.log_message(handler, '"%s" %s', "raw request", 200)

        format_string, *arguments = write_log.call_args.args
        message = format_string % tuple(arguments)
        self.assertIn("request_id=trace-abc-123", message)
        self.assertIn("method=GET", message)
        self.assertIn("route=/unmatched", message)
        self.assertIn("status=200", message)
        self.assertNotIn("access_token", message)
        self.assertNotIn("do-not-log", message)
        self.assertNotIn("raw request", message)


if __name__ == "__main__":
    unittest.main()
