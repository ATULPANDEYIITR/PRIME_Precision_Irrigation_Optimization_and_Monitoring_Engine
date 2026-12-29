"""Small dependency-free HTTP API and static dashboard server."""
from __future__ import annotations
import json
import os
import re
import time
from uuid import uuid4
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from prime_engine import __version__
from prime_engine.model import InputError, IrrigationInput, calculate_recommendation
from prime_engine.planner import calculate_multi_zone_plan
from prime_engine.forecast import calculate_seven_day_forecast
from prime_engine.telemetry import RequestMetrics, normalize_method, normalize_route
from prime_engine.store import RunStore, StoreError
from prime_engine.analytics import build_run_analytics, ALLOWED_WINDOWS

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
MAX_BODY_BYTES = 64 * 1024
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
HISTORY_ID_PATTERN = re.compile(r"[0-9a-f]{32}\Z")
STATIC_ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/history.js": ("history.js", "text/javascript; charset=utf-8"),
    "/analytics.js": ("analytics.js", "text/javascript; charset=utf-8"),
    "/ui.js": ("ui.js", "text/javascript; charset=utf-8"),
}
REQUEST_METRICS = RequestMetrics()


class PrimeRequestHandler(BaseHTTPRequestHandler):
    server_version = "PRIME"
    sys_version = ""

    def parse_request(self) -> bool:
        parsed = super().parse_request()
        if parsed:
            supplied_id = self.headers.get("X-Request-ID", "")
            if REQUEST_ID_PATTERN.fullmatch(supplied_id):
                self._prime_request_id = supplied_id
        return parsed

    def handle_one_request(self) -> None:
        started = time.perf_counter()
        self._prime_request_id = uuid4().hex
        self._prime_metrics_status: int | None = None
        try:
            super().handle_one_request()
        finally:
            status = self._prime_metrics_status
            if status is not None:
                path = urlsplit(self.path).path if getattr(self, "path", None) else "/"
                REQUEST_METRICS.record(
                    getattr(self, "command", "OTHER") or "OTHER",
                    path,
                    status,
                    time.perf_counter() - started,
                )

    def send_response(self, code: int, message: str | None = None) -> None:
        self._prime_metrics_status = code
        super().send_response(code, message)

    def _security_headers(self) -> None:
        self.send_header("X-Request-ID", self._prime_request_id)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        )

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self._security_headers()
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        if status >= 400:
            payload = {**payload, "request_id": self._prime_request_id}
        body = json.dumps(payload, separators=(",", ":"), allow_nan=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/history":
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            if len(query.get("run_type", [])) > 1 or len(query.get("limit", [])) > 1:
                self._send_json(400, {"error": "History filters must be supplied at most once."})
                return
            run_type = query.get("run_type", [None])[0]
            try:
                limit = int(query.get("limit", ["20"])[0])
                records = self.server.run_store.list_runs(run_type, limit)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except StoreError:
                self._send_json(503, {"error": "Run history is temporarily unavailable."})
            else:
                self._send_json(200, {"count": len(records), "limit": limit, "runs": records})
            return
        if path.startswith("/api/history/"):
            record_id = path.rsplit("/", 1)[-1]
            if path.count("/") != 3 or not HISTORY_ID_PATTERN.fullmatch(record_id):
                self._send_json(404, {"error": "Run record not found."})
                return
            try:
                record = self.server.run_store.get_run(record_id)
            except StoreError:
                self._send_json(503, {"error": "Run history is temporarily unavailable."})
                return
            if record is None:
                self._send_json(404, {"error": "Run record not found."})
            else:
                self._send_json(200, record)
            return
        if path == "/api/analytics":
            query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            if len(query.get("days", [])) > 1:
                self._send_json(400, {"error": "The days filter must be supplied at most once."})
                return
            try:
                days = int(query.get("days", ["14"])[0])
                if days not in ALLOWED_WINDOWS:
                    raise ValueError("days must be 7, 14 or 30.")
                records = self.server.run_store.list_runs(limit=100)
                summary = build_run_analytics(records, days=days)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            except StoreError:
                self._send_json(503, {"error": "Run analytics are temporarily unavailable."})
            else:
                self._send_json(200, summary)
            return
        if path == "/api/metrics":
            body = REQUEST_METRICS.render_prometheus().encode("utf-8")
            self._send_bytes(200, "text/plain; version=0.0.4; charset=utf-8", body)
            return
        if path == "/api/health":
            try:
                self.server.run_store.ping()
            except StoreError:
                self._send_json(503, {"status": "degraded", "service": "PRIME", "version": __version__, "database": "unavailable"})
            else:
                self._send_json(200, {"status": "ok", "service": "PRIME", "version": __version__, "database": "ok"})
            return
        asset = STATIC_ASSETS.get(path)
        if asset is None:
            self._send_json(404, {"error": "Route not found."})
            return
        filename, content_type = asset
        try:
            body = (WEB_ROOT / filename).read_bytes()
        except OSError:
            self._send_json(500, {"error": "Dashboard asset is unavailable."})
            return
        self._send_bytes(200, content_type, body)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in {"/api/recommendation", "/api/plan", "/api/forecast"}:
            self._send_json(404, {"error": "Route not found."})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            self._send_json(415, {"error": "Content-Type must be application/json."})
            return
        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else -1
        except ValueError:
            length = -1
        if length < 0:
            self._send_json(400, {"error": "A valid Content-Length header is required."})
            return
        if length > MAX_BODY_BYTES:
            self._send_json(413, {"error": "Request body exceeds the 64 KB limit."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if path == "/api/plan":
                result = calculate_multi_zone_plan(payload)
            elif path == "/api/forecast":
                result = calculate_seven_day_forecast(payload)
            else:
                result = calculate_recommendation(IrrigationInput.from_payload(payload)).to_dict()
        except UnicodeDecodeError:
            self._send_json(400, {"error": "Request body must be valid UTF-8."})
        except json.JSONDecodeError:
            self._send_json(400, {"error": "Request body must contain valid JSON."})
        except InputError as exc:
            self._send_json(400, {"error": str(exc)})
        except (OverflowError, ValueError):
            self._send_json(400, {"error": "Request contains an invalid numeric value."})
        else:
            run_type = {
                "/api/recommendation": "recommendation",
                "/api/plan": "plan",
                "/api/forecast": "forecast",
            }[path]
            try:
                record = self.server.run_store.save_run(run_type, payload, result)
            except (StoreError, ValueError):
                self._send_json(503, {"error": "The irrigation result could not be stored."})
                return
            self._send_json(
                200,
                {**result, "record_id": record["id"], "recorded_at": record["created_at"]},
            )

    def log_message(self, fmt: str, *args: object) -> None:
        # Never forward the raw request line: it can contain secrets in query strings.
        request_id = getattr(self, "_prime_request_id", "unavailable")
        method = normalize_method(getattr(self, "command", "OTHER") or "OTHER")
        route = normalize_route(getattr(self, "path", "/"))
        status = getattr(self, "_prime_metrics_status", None)
        super().log_message(
            "request_id=%s method=%s route=%s status=%s",
            request_id,
            method,
            route,
            status if status is not None else "-",
        )


def _port_from_environment() -> int:
    raw = os.environ.get("PRIME_PORT", "8080")
    try:
        port = int(raw)
    except ValueError:
        raise ValueError("PRIME_PORT must be an integer.") from None
    if not 1 <= port <= 65535:
        raise ValueError("PRIME_PORT must be between 1 and 65535.")
    return port


def create_server(
    host: str | None = None,
    port: int | None = None,
    run_store: RunStore | None = None,
) -> ThreadingHTTPServer:
    bind_host = host if host is not None else os.environ.get("PRIME_HOST", "127.0.0.1")
    bind_port = port if port is not None else _port_from_environment()
    if not bind_host.strip():
        raise ValueError("PRIME_HOST cannot be empty.")
    # Port 0 is intentionally supported for ephemeral local test servers.
    if not 0 <= bind_port <= 65535:
        raise ValueError("Port must be between 0 and 65535.")
    store = run_store if run_store is not None else RunStore.from_environment()
    try:
        server = ThreadingHTTPServer((bind_host, bind_port), PrimeRequestHandler)
    except OSError:
        if run_store is None:
            store.close()
        raise
    server.daemon_threads = True
    server.request_queue_size = 64
    server.run_store = store
    return server


def main() -> None:
    server = create_server()
    host, port = server.server_address[:2]
    print(f"PRIME {__version__} listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping PRIME.")
    finally:
        server.server_close()
        server.run_store.close()


if __name__ == "__main__":
    main()
