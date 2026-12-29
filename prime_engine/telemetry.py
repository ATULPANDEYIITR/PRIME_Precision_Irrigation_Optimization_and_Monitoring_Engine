"""Bounded, thread-safe HTTP request metrics for the PRIME API.

Only known route labels are retained. Request paths, query strings, bodies and
operator-supplied field identifiers are never used as metric labels.
"""
from __future__ import annotations

from collections import Counter
from math import isfinite
from threading import Lock


_METRIC_ROUTES = frozenset({
    "/",
    "/styles.css",
    "/app.js",
    "/api/health",
    "/api/metrics",
    "/api/analytics",
    "/api/recommendation",
    "/api/plan",
    "/api/forecast",
    "/api/history",
    "/api/history/{record_id}",
})
_METRIC_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
_DURATION_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def normalize_method(method: str) -> str:
    """Map an HTTP method to a bounded operational label."""
    candidate = method.upper() if isinstance(method, str) else ""
    return candidate if candidate in _METRIC_METHODS else "OTHER"


def normalize_route(path: str) -> str:
    """Map a request target to a known route without query-string data."""
    candidate = path.split("?", 1)[0] if isinstance(path, str) else ""
    if candidate.startswith("/api/history/") and candidate.count("/") == 3:
        record_id = candidate.rsplit("/", 1)[-1]
        if len(record_id) == 32 and all(character in "0123456789abcdef" for character in record_id):
            return "/api/history/{record_id}"
    return candidate if candidate in _METRIC_ROUTES else "/unmatched"


class RequestMetrics:
    """Collect low-cardinality request counters and latency histograms."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._request_counts: Counter[tuple[str, str, str]] = Counter()
        self._duration_buckets: dict[tuple[str, str], list[int]] = {}
        self._duration_counts: Counter[tuple[str, str]] = Counter()
        self._duration_sums: Counter[tuple[str, str]] = Counter()

    def record(self, method: str, path: str, status: int, elapsed_seconds: float) -> None:
        """Record one completed request using only bounded metric labels."""
        normalized_method = normalize_method(method)
        normalized_route = normalize_route(path)
        normalized_status = (
            str(status)
            if isinstance(status, int) and not isinstance(status, bool) and 100 <= status <= 599
            else "500"
        )

        try:
            elapsed = float(elapsed_seconds)
        except (TypeError, ValueError, OverflowError):
            elapsed = 0.0
        if not isfinite(elapsed) or elapsed < 0:
            elapsed = 0.0

        key = (normalized_method, normalized_route)
        with self._lock:
            self._request_counts[(normalized_method, normalized_route, normalized_status)] += 1
            buckets = self._duration_buckets.setdefault(key, [0] * len(_DURATION_BUCKETS))
            for index, upper_bound in enumerate(_DURATION_BUCKETS):
                if elapsed <= upper_bound:
                    buckets[index] += 1
            self._duration_counts[key] += 1
            self._duration_sums[key] += elapsed

    def render_prometheus(self) -> str:
        """Return a consistent Prometheus text exposition snapshot."""
        with self._lock:
            request_counts = dict(self._request_counts)
            duration_buckets = {key: values.copy() for key, values in self._duration_buckets.items()}
            duration_counts = dict(self._duration_counts)
            duration_sums = dict(self._duration_sums)

        lines = [
            "# HELP prime_http_requests_total Total completed HTTP requests.",
            "# TYPE prime_http_requests_total counter",
        ]
        for (method, route, status), count in sorted(request_counts.items()):
            lines.append(
                f'prime_http_requests_total{{method="{method}",route="{route}",status="{status}"}} {count}'
            )

        lines.extend([
            "# HELP prime_http_request_duration_seconds HTTP request latency in seconds.",
            "# TYPE prime_http_request_duration_seconds histogram",
        ])
        for key in sorted(duration_counts):
            method, route = key
            bucket_counts = duration_buckets[key]
            for upper_bound, count in zip(_DURATION_BUCKETS, bucket_counts):
                bound = format(upper_bound, ".3g")
                lines.append(
                    f'prime_http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="{bound}"}} {count}'
                )
            count = duration_counts[key]
            lines.append(
                f'prime_http_request_duration_seconds_bucket{{method="{method}",route="{route}",le="+Inf"}} {count}'
            )
            lines.append(
                f'prime_http_request_duration_seconds_sum{{method="{method}",route="{route}"}} '
                f'{duration_sums[key]:.6f}'
            )
            lines.append(
                f'prime_http_request_duration_seconds_count{{method="{method}",route="{route}"}} {count}'
            )

        return "\n".join(lines) + "\n"
